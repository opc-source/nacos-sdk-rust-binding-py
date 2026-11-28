import pytest

import nacos_sdk_rust_binding_py as nacos

from e2e_common import client_options


@pytest.fixture(scope="module")
def config_client():
    return nacos.NacosConfigClient(client_options())


@pytest.fixture(scope="module")
def naming_client():
    return nacos.NacosNamingClient(client_options())
