import asyncio
import hashlib
import threading

import pytest

import nacos_sdk_rust_binding_py as nacos

from e2e_common import (
    GROUP,
    NAMESPACE,
    TIMEOUT,
    client_options,
    config_missing,
    config_missing_async,
    unique,
    wait_until,
    wait_until_async,
)


def test_sync_config_roundtrip(config_client):
    data_id = unique("py-e2e-config")
    content = "hello from nacos-sdk-rust-binding-py e2e"
    try:
        assert config_client.publish_config(data_id, GROUP, content) is True
        wait_until(
            lambda: config_client.get_config(data_id, GROUP) == content,
            f"config {data_id} should become readable",
        )

        resp = config_client.get_config_resp(data_id, GROUP)
        assert resp.data_id == data_id
        assert resp.group == GROUP
        assert resp.content == content
        assert resp.md5 == hashlib.md5(content.encode()).hexdigest()

        assert config_client.remove_config(data_id, GROUP) is True
        wait_until(
            lambda: config_missing(config_client, data_id),
            f"config {data_id} should disappear after remove_config",
        )
    finally:
        try:
            config_client.remove_config(data_id, GROUP)
        except Exception:
            pass


def test_sync_config_listener(config_client):
    data_id = unique("py-e2e-config-listener")
    updates = []
    updated = threading.Event()

    def on_change(resp):
        updates.append(resp.content)
        if resp.content == "content-v2":
            updated.set()

    try:
        config_client.add_listener(data_id, GROUP, on_change)
        assert config_client.publish_config(data_id, GROUP, "content-v1") is True
        wait_until(
            lambda: config_client.get_config(data_id, GROUP) == "content-v1",
            f"config {data_id} should expose the first version",
        )

        assert config_client.publish_config(data_id, GROUP, "content-v2") is True
        assert updated.wait(TIMEOUT), f"listener should receive content-v2, got {updates!r}"
        assert updates[-1] == "content-v2"
    finally:
        try:
            config_client.remove_config(data_id, GROUP)
        except Exception:
            pass


@pytest.mark.skipif(
    NAMESPACE not in ("", "public"),
    reason="namespace alias test only applies to the public namespace",
)
def test_config_public_and_empty_namespace_aliases():
    data_id = unique("py-e2e-config-public-ns")
    content = "public namespace alias"
    public_client = nacos.NacosConfigClient(client_options(namespace="public"))
    empty_client = nacos.NacosConfigClient(client_options(namespace=""))
    try:
        assert public_client.publish_config(data_id, GROUP, content) is True
        wait_until(
            lambda: empty_client.get_config(data_id, GROUP) == content,
            f"config {data_id} should be shared by 'public' and '' namespaces",
        )
    finally:
        try:
            public_client.remove_config(data_id, GROUP)
        except Exception:
            pass


def test_async_config_roundtrip():
    async def main():
        client = nacos.AsyncNacosConfigClient(client_options())
        data_id = unique("py-e2e-async-config")
        content = "async content from nacos-sdk-rust-binding-py e2e"

        async def readable():
            try:
                return await client.get_config_resp(data_id, GROUP)
            except RuntimeError:
                return None

        try:
            assert await client.publish_config(data_id, GROUP, content) is True
            resp = await wait_until_async(
                readable, f"async config {data_id} should become readable"
            )
            assert resp.data_id == data_id
            assert resp.group == GROUP
            assert resp.content == content
            assert resp.md5 == hashlib.md5(content.encode()).hexdigest()

            assert await client.remove_config(data_id, GROUP) is True
            await wait_until_async(
                lambda: config_missing_async(client, data_id),
                f"async config {data_id} should disappear after remove_config",
            )
        finally:
            try:
                await client.remove_config(data_id, GROUP)
            except Exception:
                pass

    asyncio.run(main())


def test_async_config_listener():
    async def main():
        client = nacos.AsyncNacosConfigClient(client_options())
        data_id = unique("py-e2e-async-config-listener")
        updates = []
        updated = threading.Event()

        def on_change(resp):
            updates.append(resp.content)
            if resp.content == "async-v2":
                updated.set()

        async def has_first_version():
            try:
                return await client.get_config(data_id, GROUP) == "async-v1"
            except RuntimeError:
                return False

        try:
            await client.add_listener(data_id, GROUP, on_change)
            assert await client.publish_config(data_id, GROUP, "async-v1") is True
            await wait_until_async(
                has_first_version,
                f"async config {data_id} should expose the first version",
            )

            assert await client.publish_config(data_id, GROUP, "async-v2") is True
            assert await asyncio.to_thread(updated.wait, TIMEOUT), (
                f"listener should receive async-v2, got {updates!r}"
            )
            assert updates[-1] == "async-v2"
            await client.remove_listener(data_id, GROUP, on_change)
        finally:
            try:
                await client.remove_config(data_id, GROUP)
            except Exception:
                pass

    asyncio.run(main())
