import asyncio
import os
import time
import uuid

import nacos_sdk_rust_binding_py as nacos

SERVER_ADDR = os.environ.get("NACOS_SERVER_ADDR", "127.0.0.1:8848")
NAMESPACE = os.environ.get("NACOS_NAMESPACE", "")
USERNAME = os.environ.get("NACOS_USERNAME") or None
PASSWORD = os.environ.get("NACOS_PASSWORD") or None

GROUP = "E2E"

# Nacos can acknowledge a publish/remove before a read observes it, so every
# assertion that depends on server state polls until a deadline instead of
# sleeping for a fixed time.
TIMEOUT = 15.0
INTERVAL = 0.25


def client_options(username=USERNAME, password=PASSWORD, namespace=NAMESPACE):
    if bool(username) != bool(password):
        raise ValueError("NACOS_USERNAME and NACOS_PASSWORD must be set together")
    return nacos.ClientOptions(SERVER_ADDR, namespace, "nacos-binding-e2e", username, password)


def unique(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def wait_until(probe, message, timeout=TIMEOUT):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            result = probe()
            if result:
                return result
        except RuntimeError as exc:
            last_error = exc
        time.sleep(INTERVAL)
    raise AssertionError(f"{message} (waited {timeout}s, last error: {last_error!r})")


async def wait_until_async(probe, message, timeout=TIMEOUT):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            result = await probe()
            if result:
                return result
        except RuntimeError as exc:
            last_error = exc
        await asyncio.sleep(INTERVAL)
    raise AssertionError(f"{message} (waited {timeout}s, last error: {last_error!r})")


def config_missing(client, data_id, group=GROUP):
    try:
        client.get_config(data_id, group)
    except RuntimeError:
        return True
    return False


async def config_missing_async(client, data_id, group=GROUP):
    try:
        await client.get_config(data_id, group)
    except RuntimeError:
        return True
    return False


def has_instance(instances, ip, port):
    return any(instance.ip == ip and instance.port == port for instance in instances)
