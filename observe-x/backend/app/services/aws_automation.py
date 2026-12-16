"""
AWS Cloud Automation Service (IAM, EC2, CloudWatch, SSH Admin Execution, and Traffic Generator).
Follows boto3 session, pagination, waiter, and botocore ClientError best practices.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import io
import json
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, urlunparse

import boto3
from botocore.exceptions import ClientError, NoCredentialsError, PartialCredentialsError
import httpx
import paramiko

from agents.pricing_catalog import find_catalog_entry


LEAST_PRIVILEGE_AUTOMATION_POLICY: Dict[str, Any] = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "AetherCloudTelemetryAndEC2Scaling",
            "Effect": "Allow",
            "Action": [
                "sts:GetCallerIdentity",
                "ec2:DescribeInstances",
                "ec2:DescribeInstanceStatus",
                "ec2:StartInstances",
                "ec2:StopInstances",
                "ec2:RebootInstances",
                "ec2:ModifyInstanceAttribute",
                "cloudwatch:GetMetricStatistics",
                "cloudwatch:ListMetrics",
                "ssm:SendCommand",
                "ssm:GetCommandInvocation",
                "ssm:DescribeInstanceInformation",
            ],
            "Resource": "*",
        }
    ],
}


def build_boto3_session(cfg: Dict[str, Any]) -> boto3.Session:
    """Create a boto3 Session using explicit keys, default AWS CLI profile, or STS AssumeRole."""
    region = (cfg.get("aws_region") or "us-east-1").strip()
    access_key = (cfg.get("aws_access_key_id") or "").strip()
    secret_key = (cfg.get("aws_secret_access_key") or "").strip()
    session_token = (cfg.get("aws_session_token") or "").strip() or None
    use_default = bool(cfg.get("use_default_profile", False))
    role_arn = (cfg.get("iam_role_arn") or "").strip()

    if access_key and secret_key:
        session = boto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            aws_session_token=session_token,
            region_name=region,
        )
    elif use_default:
        session = boto3.Session(region_name=region)
    else:
        raise ValueError(
            "AWS credentials not configured. Enter AWS Access Key + Secret Key or enable Local AWS CLI Profile."
        )

    if role_arn:
        sts_client = session.client("sts")
        assumed = sts_client.assume_role(
            RoleArn=role_arn,
            RoleSessionName="aethercloud-automation-session",
            DurationSeconds=3600,
        )
        creds = assumed["Credentials"]
        session = boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
            region_name=region,
        )

    return session


def verify_iam_identity(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Verify AWS IAM caller identity and inspect attached automation policies if allowed."""
    try:
        session = build_boto3_session(cfg)
        sts_client = session.client("sts")
        identity = sts_client.get_caller_identity()
        arn = identity.get("Arn", "")
        result: Dict[str, Any] = {
            "connected": True,
            "account_id": identity.get("Account"),
            "arn": arn,
            "user_id": identity.get("UserId"),
            "region": session.region_name,
            "attached_policies": [],
        }

        if ":user/" in arn:
            user_name = arn.split(":user/")[-1].split("/")[-1]
            try:
                iam_client = session.client("iam")
                paginator = iam_client.get_paginator("list_attached_user_policies")
                policies = [
                    {"name": p["PolicyName"], "arn": p["PolicyArn"]}
                    for page in paginator.paginate(UserName=user_name)
                    for p in page.get("AttachedPolicies", [])
                ]
                result["attached_policies"] = policies
            except ClientError:
                result["attached_policies_note"] = "IAM list_attached_user_policies not permitted for this principal"

        return result
    except (ValueError, NoCredentialsError, PartialCredentialsError) as exc:
        return {"connected": False, "error": str(exc)}
    except ClientError as exc:
        err = exc.response.get("Error", {})
        return {"connected": False, "error": f"{err.get('Code', 'ClientError')}: {err.get('Message', str(exc))}"}


def provision_iam_automation_user(
    cfg: Dict[str, Any],
    iam_user_name: str,
    policy_name: str,
    create_access_key: bool = False,
) -> Dict[str, Any]:
    """
    Create or reuse a scoped IAM automation user + policy in the connected AWS account.
    Requires administrative IAM privileges on the currently configured credentials.
    """
    session = build_boto3_session(cfg)
    sts_client = session.client("sts")
    account_id = sts_client.get_caller_identity()["Account"]
    iam_client = session.client("iam")

    user_created = False
    try:
        iam_client.create_user(UserName=iam_user_name)
        user_created = True
    except iam_client.exceptions.EntityAlreadyExistsException:
        user_created = False

    policy_arn = f"arn:aws:iam::{account_id}:policy/{policy_name}"
    policy_created = False
    try:
        created_pol = iam_client.create_policy(
            PolicyName=policy_name,
            PolicyDocument=json.dumps(LEAST_PRIVILEGE_AUTOMATION_POLICY),
            Description="Scoped AetherCloud EC2/CloudWatch/SSM automation policy",
        )
        policy_arn = created_pol["Policy"]["Arn"]
        policy_created = True
    except iam_client.exceptions.EntityAlreadyExistsException:
        policy_created = False

    iam_client.attach_user_policy(UserName=iam_user_name, PolicyArn=policy_arn)

    generated_keys = None
    if create_access_key:
        key_resp = iam_client.create_access_key(UserName=iam_user_name)
        ak = key_resp["AccessKey"]
        generated_keys = {
            "aws_access_key_id": ak["AccessKeyId"],
            "aws_secret_access_key": ak["SecretAccessKey"],
        }

    return {
        "status": "PROVISIONED",
        "account_id": account_id,
        "iam_user_name": iam_user_name,
        "user_created": user_created,
        "policy_arn": policy_arn,
        "policy_created": policy_created,
        "generated_keys": generated_keys,
    }


def list_ec2_instances(cfg: Dict[str, Any], instance_id_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """List EC2 instances in the configured AWS region using boto3 pagination."""
    session = build_boto3_session(cfg)
    ec2_client = session.client("ec2")
    paginator = ec2_client.get_paginator("describe_instances")
    kwargs: Dict[str, Any] = {}
    if instance_id_filter:
        kwargs["InstanceIds"] = [instance_id_filter.strip()]

    instances: List[Dict[str, Any]] = []
    for page in paginator.paginate(**kwargs):
        for res in page.get("Reservations", []):
            for inst in res.get("Instances", []):
                tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                cpu_opts = inst.get("CpuOptions", {})
                vcpus = int(cpu_opts.get("CoreCount", 1)) * int(cpu_opts.get("ThreadsPerCore", 1))
                inst_type = inst.get("InstanceType", "t3.micro")
                cat = find_catalog_entry("AWS", inst_type)
                instances.append(
                    {
                        "instance_id": inst.get("InstanceId"),
                        "name": tags.get("Name") or inst.get("InstanceId"),
                        "instance_type": inst_type,
                        "state": inst.get("State", {}).get("Name"),
                        "public_ip": inst.get("PublicIpAddress"),
                        "private_ip": inst.get("PrivateIpAddress"),
                        "availability_zone": inst.get("Placement", {}).get("AvailabilityZone"),
                        "vcpus": cat["vcpus"] if cat else max(1, vcpus),
                        "ram_gb": cat["ram_gb"] if cat else 2.0,
                        "hourly_cost_usd": cat["hourly_usd"] if cat else 0.0416,
                    }
                )
    return instances


def fetch_cloudwatch_ec2_metrics(cfg: Dict[str, Any], instance_id: str) -> Dict[str, Any]:
    """Fetch recent CloudWatch CPUUtilization and NetworkIn/Out bytes for an EC2 instance."""
    session = build_boto3_session(cfg)
    cw_client = session.client("cloudwatch")
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=20)
    dims = [{"Name": "InstanceId", "Value": instance_id}]

    def _latest_avg(metric_name: str, unit: Optional[str] = None) -> Optional[float]:
        params: Dict[str, Any] = {
            "Namespace": "AWS/EC2",
            "MetricName": metric_name,
            "Dimensions": dims,
            "StartTime": start_time,
            "EndTime": end_time,
            "Period": 300,
            "Statistics": ["Average"],
        }
        if unit:
            params["Unit"] = unit
        resp = cw_client.get_metric_statistics(**params)
        dps = sorted(resp.get("Datapoints", []), key=lambda d: d["Timestamp"])
        return round(float(dps[-1]["Average"]), 3) if dps else None

    cpu_pct = _latest_avg("CPUUtilization", "Percent")
    net_in_bytes = _latest_avg("NetworkIn", "Bytes") or 0.0
    net_out_bytes = _latest_avg("NetworkOut", "Bytes") or 0.0
    net_mbps = round(((net_in_bytes + net_out_bytes) * 8.0) / (300.0 * 1_000_000.0), 4)

    return {
        "cpu_percent": cpu_pct,
        "network_mbps": net_mbps,
        "source": "aws_cloudwatch_ec2",
    }


def _load_paramiko_pkey(pem_text: str) -> paramiko.PKey:
    """Parse PEM text into a Paramiko private key (Ed25519, RSA, or ECDSA)."""
    clean_pem = pem_text.strip()
    if not clean_pem:
        raise ValueError("SSH private key (.pem) is empty.")
    last_err: Optional[Exception] = None
    for key_cls in (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey):
        try:
            return key_cls.from_private_key(io.StringIO(clean_pem))
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Unsupported or invalid SSH private key format: {last_err}")


def ssh_collect_ec2_telemetry(cfg: Dict[str, Any], sample_seconds: float = 1.0) -> Dict[str, Any]:
    """
    Connect to EC2 IP via SSH with configured key & optional sudo admin privileges
    and collect multi-window OS CPU% (avg, peak, user, system, iowait), load average,
    RAM%, Network Mbps, and live local app /stats request telemetry.
    """
    host = (cfg.get("ec2_ip_address") or "").strip()
    username = (cfg.get("ssh_username") or "ubuntu").strip()
    port = int(cfg.get("ssh_port") or 22)
    pem_text = cfg.get("ssh_private_key_pem") or ""
    use_sudo = bool(cfg.get("use_sudo_admin", True))
    endpoint_raw = (cfg.get("endpoint_url") or "").strip()
    health_port: Optional[int] = None
    if endpoint_raw:
        ep = endpoint_raw if "://" in endpoint_raw else f"http://{endpoint_raw}"
        parsed_ep = urlparse(ep)
        health_port = parsed_ep.port or (443 if parsed_ep.scheme == "https" else 80)

    if not host:
        raise ValueError("EC2 IP address is required for SSH collection.")

    pkey = _load_paramiko_pkey(pem_text)
    prefix = "sudo -n " if use_sudo else ""
    win_dt = 0.4
    n_wins = max(2, min(6, int(round(sample_seconds / win_dt))))
    health_check_snippet = (
        f"import urllib.request, json as _json; app_ms=''; app_rps=0.0; app_active=0; app_total=0; app_avg_ms=0.0\n"
        f"try:\n"
        f" hp0=time.perf_counter(); urllib.request.urlopen('http://127.0.0.1:{health_port}/', timeout=2.5).read(128)\n"
        f" app_ms=round((time.perf_counter()-hp0)*1000.0, 2)\n"
        f"except Exception:\n app_ms=''\n"
        f"try:\n"
        f" st=_json.loads(urllib.request.urlopen('http://127.0.0.1:{health_port}/stats', timeout=1.5).read().decode())\n"
        f" app_rps=float(st.get('recent_rps',0.0)); app_active=int(st.get('active_requests',0)); app_total=int(st.get('total_requests',0)); app_avg_ms=float(st.get('avg_work_ms',0.0))\n"
        f"except Exception:\n pass\n"
        if health_port
        else "app_ms=''; app_rps=0.0; app_active=0; app_total=0; app_avg_ms=0.0\n"
    )
    py_probe = (
        "import time, os\n"
        "def _stat(): return [int(x) for x in open('/proc/stat').readline().split()[1:]]\n"
        "def _net(): return sum(int(l.split()[1])+int(l.split()[9]) for l in open('/proc/net/dev').readlines()[2:] if not l.strip().startswith('lo:'))\n"
        "samples=[]\n"
        "t_prev=_stat(); n_start=_net(); t_wall0=time.perf_counter()\n"
        f"for _ in range({n_wins}):\n"
        f" time.sleep({win_dt})\n"
        " t_cur=_stat()\n"
        " dt=max(1, sum(t_cur)-sum(t_prev))\n"
        " idle=(t_cur[3]+(t_cur[4] if len(t_cur)>4 else 0))-(t_prev[3]+(t_prev[4] if len(t_prev)>4 else 0))\n"
        " usr=(t_cur[0]+t_cur[1])-(t_prev[0]+t_prev[1])\n"
        " sys_t=t_cur[2]-t_prev[2]\n"
        " iow=(t_cur[4] if len(t_cur)>4 else 0)-(t_prev[4] if len(t_prev)>4 else 0)\n"
        " samples.append((100.0*(1.0-max(0,idle)/dt), 100.0*max(0,usr)/dt, 100.0*max(0,sys_t)/dt, 100.0*max(0,iow)/dt))\n"
        " t_prev=t_cur\n"
        "n_end=_net(); elapsed=max(0.1, time.perf_counter()-t_wall0)\n"
        "cpu=round(sum(s[0] for s in samples)/len(samples), 2)\n"
        "cpu_peak=round(max(s[0] for s in samples), 2)\n"
        "cpu_usr=round(sum(s[1] for s in samples)/len(samples), 2)\n"
        "cpu_sys=round(sum(s[2] for s in samples)/len(samples), 2)\n"
        "cpu_iow=round(sum(s[3] for s in samples)/len(samples), 2)\n"
        "load1=round(float(open('/proc/loadavg').read().split()[0]), 2)\n"
        "mem={k:int(v.split()[0]) for k,v in (l.split(':') for l in open('/proc/meminfo') if ':' in l)}\n"
        "tot_mb=round(mem.get('MemTotal',1024000)/1024.0, 1)\n"
        "avail_mb=round(mem.get('MemAvailable',mem.get('MemFree',512000))/1024.0, 1)\n"
        "ram_pct=round(100.0*max(0.0, tot_mb-avail_mb)/max(1.0, tot_mb), 2)\n"
        "net_mbps=round(max(0, n_end-n_start)*8.0/(elapsed*1000000.0), 4)\n"
        f"{health_check_snippet}"
        "print(f'VCPUS={os.cpu_count() or 2} RAM_TOTAL_MB={tot_mb} RAM_PCT={ram_pct} CPU_PCT={cpu} CPU_PEAK={cpu_peak} CPU_USR={cpu_usr} CPU_SYS={cpu_sys} CPU_IOW={cpu_iow} LOAD1={load1} NET_MBPS={net_mbps} APP_MS={app_ms} APP_RPS={app_rps} APP_ACTIVE={app_active} APP_TOTAL={app_total} APP_AVG_MS={app_avg_ms}')"
    )
    probe_cmd = f'{prefix}python3 - << "PYEOF"\n{py_probe}\nPYEOF'

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    t0 = time.perf_counter()
    try:
        ssh.connect(hostname=host, port=port, username=username, pkey=pkey, timeout=10.0)
        _, stdout, stderr = ssh.exec_command(probe_cmd, timeout=20.0)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
    finally:
        ssh.close()
    ssh_rtt_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if not out and err:
        raise RuntimeError(f"SSH command returned error: {err}")

    def _f(pat: str, default: float = 0.0) -> float:
        m = re.search(pat, out)
        return float(m.group(1)) if m else default

    vcpus = int(_f(r"VCPUS=(\d+)", 2))
    ram_total_mb = _f(r"RAM_TOTAL_MB=([\d.]+)", 1024.0)
    ram_pct = _f(r"RAM_PCT=([\d.]+)", 0.0)
    cpu_pct = _f(r"CPU_PCT=([\d.]+)", 0.0)
    cpu_peak = _f(r"CPU_PEAK=([\d.]+)", cpu_pct)
    cpu_usr = _f(r"CPU_USR=([\d.]+)", 0.0)
    cpu_sys = _f(r"CPU_SYS=([\d.]+)", 0.0)
    cpu_iow = _f(r"CPU_IOW=([\d.]+)", 0.0)
    load1 = _f(r"LOAD1=([\d.]+)", 0.0)
    net_mbps = _f(r"NET_MBPS=([\d.]+)", 0.0)
    app_ms_m = re.search(r"APP_MS=([\d.]+)", out)
    app_ms = float(app_ms_m.group(1)) if app_ms_m else round(max(5.0, ssh_rtt_ms - sample_seconds * 1000.0), 2)
    app_rps = _f(r"APP_RPS=([\d.]+)", 0.0)
    app_active = int(_f(r"APP_ACTIVE=(\d+)", 0))
    app_total = int(_f(r"APP_TOTAL=(\d+)", 0))
    app_avg_ms = _f(r"APP_AVG_MS=([\d.]+)", 0.0)

    return {
        "host": host,
        "username": username,
        "sudo_used": use_sudo,
        "vcpus": vcpus,
        "ram_total_gb": round(ram_total_mb / 1024.0, 2),
        "cpu_percent": cpu_pct,
        "cpu_peak_percent": cpu_peak,
        "cpu_user_percent": cpu_usr,
        "cpu_system_percent": cpu_sys,
        "cpu_iowait_percent": cpu_iow,
        "load_avg_1m": load1,
        "ram_percent": ram_pct,
        "network_mbps": net_mbps,
        "execution_time_ms": app_ms,
        "app_latency_ms": float(app_ms_m.group(1)) if app_ms_m else None,
        "app_recent_rps": app_rps,
        "app_active_requests": app_active,
        "app_total_requests": app_total,
        "app_avg_work_ms": app_avg_ms,
        "raw_output": out,
        "source": "ec2_ssh_admin" if use_sudo else "ec2_ssh",
    }


def ssh_execute_command(cfg: Dict[str, Any], command: str) -> Dict[str, Any]:
    """Execute a validated operational command on the EC2 host via SSH (optionally with sudo)."""
    host = (cfg.get("ec2_ip_address") or "").strip()
    username = (cfg.get("ssh_username") or "ubuntu").strip()
    port = int(cfg.get("ssh_port") or 22)
    pem_text = cfg.get("ssh_private_key_pem") or ""
    use_sudo = bool(cfg.get("use_sudo_admin", True))

    if not host:
        raise ValueError("EC2 IP address is required for SSH execution.")
    if not command.strip():
        raise ValueError("SSH command must not be empty.")

    pkey = _load_paramiko_pkey(pem_text)
    full_cmd = f"sudo -n {command.strip()}" if (use_sudo and not command.strip().startswith("sudo")) else command.strip()

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(hostname=host, port=port, username=username, pkey=pkey, timeout=10.0)
        _, stdout, stderr = ssh.exec_command(full_cmd, timeout=20.0)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
    finally:
        ssh.close()

    return {
        "host": host,
        "command": full_cmd,
        "exit_code": exit_code,
        "stdout": out[:4000],
        "stderr": err[:2000],
    }


def resize_ec2_instance(cfg: Dict[str, Any], instance_id: str, target_instance_type: str) -> Dict[str, Any]:
    """Stop EC2 instance -> modify instance type -> start EC2 instance using boto3 waiters."""
    session = build_boto3_session(cfg)
    ec2_client = session.client("ec2")

    ec2_client.stop_instances(InstanceIds=[instance_id])
    stop_waiter = ec2_client.get_waiter("instance_stopped")
    stop_waiter.wait(InstanceIds=[instance_id])

    ec2_client.modify_instance_attribute(
        InstanceId=instance_id,
        InstanceType={"Value": target_instance_type},
    )

    ec2_client.start_instances(InstanceIds=[instance_id])
    start_waiter = ec2_client.get_waiter("instance_running")
    start_waiter.wait(InstanceIds=[instance_id])

    return {
        "status": "RESIZED",
        "instance_id": instance_id,
        "new_instance_type": target_instance_type,
        "region": session.region_name,
    }


def ec2_lifecycle_action(cfg: Dict[str, Any], instance_id: str, action: str) -> Dict[str, Any]:
    """Perform START, STOP, or REBOOT on an EC2 instance."""
    act = action.upper().strip()
    session = build_boto3_session(cfg)
    ec2_client = session.client("ec2")

    if act == "START":
        ec2_client.start_instances(InstanceIds=[instance_id])
    elif act == "STOP":
        ec2_client.stop_instances(InstanceIds=[instance_id])
    elif act == "REBOOT":
        ec2_client.reboot_instances(InstanceIds=[instance_id])
    else:
        raise ValueError(f"Unsupported EC2 lifecycle action: {action}")

    return {"status": f"{act}_INITIATED", "instance_id": instance_id, "region": session.region_name}


def send_traffic_to_endpoint(
    target_url: str,
    requests_count: int = 25,
    concurrency: int = 5,
    method: str = "GET",
    ssh_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Send concurrent real HTTP traffic against the configured EC2 IP endpoint and measure
    latency distribution, throughput Mbps, HTTP status breakdown, and concurrent SSH CPU/RAM.
    """
    raw = target_url.strip()
    if not raw:
        raise ValueError("Target EC2 IP or endpoint URL is required.")
    if not raw.startswith(("http://", "https://")):
        raw = f"http://{raw}"
    parsed = urlparse(raw)
    if not parsed.netloc:
        raise ValueError("Invalid endpoint URL / IP address.")

    http_method = method.upper().strip()
    if http_method not in ("GET", "POST", "HEAD"):
        raise ValueError("Method must be GET, POST, or HEAD.")

    latencies: List[float] = []
    status_counts: Dict[str, int] = {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "error": 0}
    total_bytes = 0
    sample_error: Optional[str] = None
    ssh_sample: Optional[Dict[str, Any]] = None

    def _hit_once(client: httpx.Client) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            resp = client.request(http_method, raw)
            ms = (time.perf_counter() - t0) * 1000.0
            return {"ok": True, "status": resp.status_code, "ms": ms, "bytes": len(resp.content or b"")}
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000.0
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "ms": ms, "bytes": 0}

    def _ssh_burst_sample() -> Optional[Dict[str, Any]]:
        if not ssh_cfg or not (ssh_cfg.get("ec2_ip_address") or "").strip() or not (ssh_cfg.get("ssh_private_key_pem") or "").strip():
            return None
        time.sleep(0.7)
        try:
            return ssh_collect_ec2_telemetry(ssh_cfg, sample_seconds=2.0)
        except Exception:
            return None

    bounded_reqs = max(1, min(requests_count, 500))
    wall_start = time.perf_counter()
    with httpx.Client(timeout=8.0, follow_redirects=True) as client:
        with ThreadPoolExecutor(max_workers=max(1, min(concurrency, 30)) + 1) as pool:
            ssh_fut = pool.submit(_ssh_burst_sample) if bounded_reqs >= 5 else None
            futures = [pool.submit(_hit_once, client) for _ in range(bounded_reqs)]
            for fut in as_completed(futures):
                res = fut.result()
                total_bytes += res["bytes"]
                if res["ok"]:
                    latencies.append(res["ms"])
                    code = int(res["status"])
                    bucket = f"{code // 100}xx"
                    status_counts[bucket] = status_counts.get(bucket, 0) + 1
                else:
                    status_counts["error"] += 1
                    if not sample_error:
                        sample_error = res["error"]
            if ssh_fut:
                ssh_sample = ssh_fut.result()

    total_wall_s = max(0.01, time.perf_counter() - wall_start)
    throughput_mbps = round((total_bytes * 8.0) / (total_wall_s * 1_000_000.0), 4)

    if latencies:
        lat_sorted = sorted(latencies)
        min_ms = round(lat_sorted[0], 2)
        avg_ms = round(sum(lat_sorted) / len(lat_sorted), 2)
        p95_idx = min(len(lat_sorted) - 1, int(0.95 * (len(lat_sorted) - 1)))
        p95_ms = round(lat_sorted[p95_idx], 2)
        max_ms = round(lat_sorted[-1], 2)
    else:
        min_ms = avg_ms = p95_ms = max_ms = 0.0

    return {
        "target_url": raw,
        "method": http_method,
        "requests_sent": bounded_reqs,
        "concurrency": concurrency,
        "duration_seconds": round(total_wall_s, 3),
        "rps": round(bounded_reqs / total_wall_s, 2),
        "throughput_mbps": throughput_mbps,
        "total_bytes": total_bytes,
        "min_latency_ms": min_ms,
        "avg_latency_ms": avg_ms,
        "p95_latency_ms": p95_ms,
        "max_latency_ms": max_ms,
        "status_counts": status_counts,
        "sample_error": sample_error,
        "ssh_cpu_percent": ssh_sample.get("cpu_percent") if ssh_sample else None,
        "ssh_cpu_peak_percent": ssh_sample.get("cpu_peak_percent") if ssh_sample else None,
        "ssh_user_cpu_percent": ssh_sample.get("cpu_user_percent") if ssh_sample else None,
        "ssh_system_cpu_percent": ssh_sample.get("cpu_system_percent") if ssh_sample else None,
        "ssh_iowait_percent": ssh_sample.get("cpu_iowait_percent") if ssh_sample else None,
        "ssh_load_avg_1m": ssh_sample.get("load_avg_1m") if ssh_sample else None,
        "ssh_ram_percent": ssh_sample.get("ram_percent") if ssh_sample else None,
        "ssh_net_mbps": ssh_sample.get("network_mbps") if ssh_sample else None,
        "app_recent_rps": ssh_sample.get("app_recent_rps") if ssh_sample else None,
        "app_total_requests": ssh_sample.get("app_total_requests") if ssh_sample else None,
    }


def replace_url_host(url: str, new_host: str) -> str:
    """Replace only the hostname in a URL (or bare host[:port][/path]), preserving scheme, port, path, and query."""
    raw = (url or "").strip()
    host = (new_host or "").strip()
    if not raw or not host:
        return raw
    has_scheme = "://" in raw
    parsed = urlparse(raw if has_scheme else f"http://{raw}")
    if not parsed.hostname:
        return raw
    netloc = f"{host}:{parsed.port}" if parsed.port else host
    rebuilt = urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment))
    return rebuilt if has_scheme else rebuilt.split("://", 1)[1]


def sync_ec2_public_ip(
    cfg_obj: Any,
    cfg_dict: Dict[str, Any],
    db: Any = None,
    ec2_info: Optional[Dict[str, Any]] = None,
    target_url: Optional[str] = None,
) -> tuple[Optional[Dict[str, Any]], Optional[str], bool]:
    """
    Sync saved AWSConfig.ec2_ip_address & endpoint_url with the EC2 instance's current Public IP
    (AWS assigns a new ephemeral Public IP after EC2 Stop/Start).
    """
    instance_id = (getattr(cfg_obj, "ec2_instance_id", None) or "").strip() if cfg_obj else ""
    if not instance_id:
        return ec2_info, target_url, False

    if ec2_info is None and ((cfg_dict.get("aws_access_key_id") and cfg_dict.get("aws_secret_access_key")) or cfg_dict.get("use_default_profile")):
        try:
            found = list_ec2_instances(cfg_dict, instance_id_filter=instance_id)
            ec2_info = found[0] if found else None
        except Exception:
            ec2_info = None

    new_ip = ((ec2_info or {}).get("public_ip") or "").strip()
    if not new_ip:
        return ec2_info, target_url, False

    old_ip = (getattr(cfg_obj, "ec2_ip_address", None) or "").strip()
    changed = False
    if old_ip != new_ip:
        cfg_obj.ec2_ip_address = new_ip
        cfg_dict["ec2_ip_address"] = new_ip
        existing_ep = (getattr(cfg_obj, "endpoint_url", None) or "").strip()
        cfg_obj.endpoint_url = replace_url_host(existing_ep, new_ip) if existing_ep else f"http://{new_ip}"
        cfg_dict["endpoint_url"] = cfg_obj.endpoint_url
        changed = True
        if db is not None:
            db.commit()

    resolved_target = target_url
    if target_url and old_ip and old_ip != new_ip:
        t_raw = target_url.strip()
        parsed_t = urlparse(t_raw if "://" in t_raw else f"http://{t_raw}")
        if parsed_t.hostname == old_ip:
            resolved_target = replace_url_host(t_raw, new_ip)

    return ec2_info, resolved_target, changed


def resolve_ec2_cloud_node(
    db: Any,
    node_cls: Any,
    node_name: str,
    region: str,
    instance_id: Optional[str],
    instance_type: str,
    vcpus: int,
    ram_gb: float,
    hourly_cost: float,
    sla_target_ms: float = 250.0,
    preserve_scaled: bool = False,
) -> Any:
    """
    Resolve a single canonical CloudNode for an EC2 instance (matching by container_id
    or name so traffic load tests and Auto-Monitor write to the same node).
    """
    node = None
    if instance_id:
        matches = db.query(node_cls).filter(node_cls.container_id == instance_id).all()
        if matches:
            node = next((n for n in matches if n.name == node_name), None) or matches[0]
    if not node:
        node = db.query(node_cls).filter(node_cls.name == node_name).first()

    if not node:
        node = node_cls(
            name=node_name,
            node_type="VM",
            provider="AWS",
            region=region,
            instance_type=instance_type,
            allocated_vcpus=vcpus,
            allocated_ram_gb=ram_gb,
            hourly_cost_usd=hourly_cost,
            sla_target_ms=sla_target_ms,
            container_id=instance_id,
            status="RUNNING",
        )
        db.add(node)
        db.flush()
    else:
        if not (preserve_scaled and node.status == "SCALED"):
            node.instance_type = instance_type
            node.allocated_vcpus = vcpus
            node.allocated_ram_gb = ram_gb
            node.hourly_cost_usd = hourly_cost
        if instance_id and not node.container_id:
            node.container_id = instance_id
    return node
