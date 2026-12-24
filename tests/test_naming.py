import asyncio
import threading

import pytest

import nacos_sdk_rust_binding_py as nacos

from e2e_common import (
    GROUP,
    NAMESPACE,
    TIMEOUT,
    client_options,
    has_instance,
    unique,
    wait_until,
    wait_until_async,
)


def _all_instances(naming_client, service_name):
    return naming_client.get_all_instances(service_name, GROUP)


async def _empty_async(client, service_name):
    return not await client.get_all_instances(service_name, GROUP)


def test_sync_register_query_deregister(naming_client):
    service_name = unique("py-e2e-svc")
    instance = nacos.NacosServiceInstance("127.0.0.1", 18080)
    try:
        naming_client.register_instance(service_name, GROUP, instance)

        def registered():
            found = _all_instances(naming_client, service_name)
            return found if has_instance(found, "127.0.0.1", 18080) else None

        instances = wait_until(registered, f"instance of {service_name} should be registered")
        assert len(instances) == 1

        selected = naming_client.select_instances(service_name, GROUP)
        assert has_instance(selected, "127.0.0.1", 18080)

        healthy = wait_until(
            lambda: naming_client.select_one_healthy_instance(service_name, GROUP),
            f"a healthy instance of {service_name} should be selectable",
        )
        assert (healthy.ip, healthy.port) == ("127.0.0.1", 18080)

        naming_client.deregister_instance(service_name, GROUP, instance)
        wait_until(
            lambda: not _all_instances(naming_client, service_name),
            f"instances of {service_name} should disappear after deregister_instance",
        )
    finally:
        try:
            naming_client.deregister_instance(service_name, GROUP, instance)
        except Exception:
            pass


def test_sync_batch_register_and_subscribe(naming_client):
    service_name = unique("py-e2e-svc-batch")
    first = nacos.NacosServiceInstance("127.0.0.1", 18081)
    second = nacos.NacosServiceInstance("127.0.0.2", 18082)
    pushes = []
    pushed = threading.Event()

    def on_event(instances):
        pushes.append([(instance.ip, instance.port) for instance in instances])
        if has_instance(instances, "127.0.0.2", 18082):
            pushed.set()

    try:
        naming_client.subscribe(service_name, GROUP, None, on_event)
        naming_client.batch_register_instance(service_name, GROUP, [first, second])
        wait_until(
            lambda: len(_all_instances(naming_client, service_name)) == 2,
            f"both instances of {service_name} should be registered",
        )
        assert pushed.wait(TIMEOUT), f"subscription should receive 127.0.0.2:18082, got {pushes!r}"
        assert has_instance(naming_client.select_instances(service_name, GROUP), "127.0.0.2", 18082)
    finally:
        for instance in (first, second):
            try:
                naming_client.deregister_instance(service_name, GROUP, instance)
            except Exception:
                pass


@pytest.mark.skipif(
    NAMESPACE not in ("", "public"),
    reason="namespace alias test only applies to the public namespace",
)
def test_naming_public_and_empty_namespace_aliases():
    public_client = nacos.NacosNamingClient(client_options(namespace="public"))
    empty_client = nacos.NacosNamingClient(client_options(namespace=""))
    service_name = unique("py-e2e-svc-public-ns")
    instance = nacos.NacosServiceInstance("127.0.0.1", 18088)
    try:
        public_client.register_instance(service_name, GROUP, instance)
        wait_until(
            lambda: has_instance(
                empty_client.get_all_instances(service_name, GROUP), "127.0.0.1", 18088
            ),
            f"instance of {service_name} should be shared by 'public' and '' namespaces",
        )
    finally:
        try:
            public_client.deregister_instance(service_name, GROUP, instance)
        except Exception:
            pass


def test_async_register_query_deregister():
    async def main():
        client = nacos.AsyncNacosNamingClient(client_options())
        service_name = unique("py-e2e-async-svc")
        instance = nacos.NacosServiceInstance("127.0.0.1", 18083)
        try:
            await client.register_instance(service_name, GROUP, instance)

            async def registered():
                found = await client.get_all_instances(service_name, GROUP)
                return found if has_instance(found, "127.0.0.1", 18083) else None

            await wait_until_async(
                registered, f"async instance of {service_name} should be registered"
            )

            healthy = await wait_until_async(
                lambda: client.select_one_healthy_instance(service_name, GROUP),
                f"a healthy async instance of {service_name} should be selectable",
            )
            assert (healthy.ip, healthy.port) == ("127.0.0.1", 18083)

            await client.deregister_instance(service_name, GROUP, instance)
            await wait_until_async(
                lambda: _empty_async(client, service_name),
                f"instances of {service_name} should disappear after deregister_instance",
            )
        finally:
            try:
                await client.deregister_instance(service_name, GROUP, instance)
            except Exception:
                pass

    asyncio.run(main())


def test_async_subscribe():
    async def main():
        client = nacos.AsyncNacosNamingClient(client_options())
        service_name = unique("py-e2e-async-svc-subscribe")
        instance = nacos.NacosServiceInstance("127.0.0.1", 18084)
        pushes = []
        pushed = threading.Event()

        def on_event(instances):
            pushes.append([(instance.ip, instance.port) for instance in instances])
            if has_instance(instances, "127.0.0.1", 18084):
                pushed.set()

        try:
            await client.subscribe(service_name, GROUP, None, on_event)
            await client.register_instance(service_name, GROUP, instance)
            assert await asyncio.to_thread(pushed.wait, TIMEOUT), (
                f"subscription should receive 127.0.0.1:18084, got {pushes!r}"
            )
            await client.un_subscribe(service_name, GROUP, None, on_event)
        finally:
            try:
                await client.deregister_instance(service_name, GROUP, instance)
            except Exception:
                pass

    asyncio.run(main())
