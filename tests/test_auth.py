import pytest

import nacos_sdk_rust_binding_py as nacos

from e2e_common import GROUP, PASSWORD, USERNAME, client_options, unique, wait_until

pytestmark = pytest.mark.skipif(
    not (USERNAME and PASSWORD),
    reason="NACOS_USERNAME/NACOS_PASSWORD are not set",
)


def test_anonymous_access_is_rejected():
    # A read of a missing config fails on an auth-disabled server too, so only a
    # write proves this server is really enforcing authentication.
    data_id = unique("py-e2e-auth-forbidden")
    anonymous = nacos.NacosConfigClient(client_options(username=None, password=None))
    try:
        with pytest.raises(RuntimeError):
            anonymous.publish_config(data_id, GROUP, "must be rejected")
    finally:
        try:
            anonymous.remove_config(data_id, GROUP)
        except Exception:
            pass


def test_config_roundtrip_with_auth(config_client):
    data_id = unique("py-e2e-auth-config")
    content = "config written with username/password auth"
    try:
        assert config_client.publish_config(data_id, GROUP, content) is True
        wait_until(
            lambda: config_client.get_config(data_id, GROUP) == content,
            f"authenticated config {data_id} should become readable",
        )
    finally:
        try:
            config_client.remove_config(data_id, GROUP)
        except Exception:
            pass


def test_naming_roundtrip_with_auth(naming_client):
    service_name = unique("py-e2e-auth-svc")
    instance = nacos.NacosServiceInstance("127.0.0.1", 18085)
    try:
        naming_client.register_instance(service_name, GROUP, instance)
        wait_until(
            lambda: any(
                found.ip == "127.0.0.1" and found.port == 18085
                for found in naming_client.get_all_instances(service_name, GROUP)
            ),
            f"authenticated instance of {service_name} should be registered",
        )
    finally:
        try:
            naming_client.deregister_instance(service_name, GROUP, instance)
        except Exception:
            pass
