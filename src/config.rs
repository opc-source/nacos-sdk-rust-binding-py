#![deny(clippy::all)]

use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::types::PyAnyMethods;
use pyo3::{Bound, Py, PyAny, PyErr, PyResult, Python, pyclass, pymethods};

use std::sync::Arc;

/// Client api of Nacos Config.
#[pyclass(module = "nacos_sdk_rust_binding_py")]
pub struct NacosConfigClient {
    inner: nacos_sdk::api::config::ConfigService,
}

#[pymethods]
impl NacosConfigClient {
    /// Build a Config Client.
    #[new]
    pub fn new(client_options: crate::ClientOptions) -> PyResult<Self> {
        let props = nacos_sdk::api::props::ClientProps::new()
            .server_addr(client_options.server_addr)
            .namespace(client_options.namespace)
            .app_name(
                client_options
                    .app_name
                    .unwrap_or(nacos_sdk::api::constants::UNKNOWN.to_string()),
            )
            .config_load_cache_at_start(client_options.config_load_cache_at_start.unwrap_or(false));

        let props = if let Some(ep) = client_options.endpoint {
            props.endpoint(ep)
        } else {
            props
        };

        // need enable_auth_plugin_http with username & password
        let is_enable_auth_http =
            client_options.username.is_some() && client_options.password.is_some();
        // need enable_auth_plugin_aliyun with access_key & access_secret
        let is_enable_auth_aliyun =
            client_options.access_key.is_some() && client_options.access_secret.is_some();

        let props = if is_enable_auth_http {
            props
                .auth_username(client_options.username.unwrap())
                .auth_password(client_options.password.unwrap())
        } else if is_enable_auth_aliyun {
            props
                .auth_access_key(client_options.access_key.unwrap())
                .auth_access_secret(client_options.access_secret.unwrap())
                .auth_signature_region_id(client_options.signature_region_id.unwrap())
        } else {
            props
        };

        let config_service_builder = if is_enable_auth_http {
            nacos_sdk::api::config::ConfigServiceBuilder::new(props).enable_auth_plugin_http()
        } else if is_enable_auth_aliyun {
            nacos_sdk::api::config::ConfigServiceBuilder::new(props).enable_auth_plugin_aliyun()
        } else {
            nacos_sdk::api::config::ConfigServiceBuilder::new(props)
        };

        let config_service = crate::block_on(config_service_builder.build())
            .map_err(|nacos_err| PyRuntimeError::new_err(format!("{:?}", &nacos_err)))?;

        Ok(NacosConfigClient {
            inner: config_service,
        })
    }

    /// Get config's content.
    /// If it fails, pay attention to err
    pub fn get_config(&self, data_id: String, group: String) -> PyResult<String> {
        let resp = self.get_config_resp(data_id, group)?;
        Ok(resp.content)
    }

    /// Get NacosConfigResponse.
    /// If it fails, pay attention to err
    pub fn get_config_resp(&self, data_id: String, group: String) -> PyResult<NacosConfigResponse> {
        let future = self.inner.get_config(data_id, group);
        let config_resp = crate::block_on(future)
            .map_err(|nacos_err| PyRuntimeError::new_err(format!("{:?}", &nacos_err)))?;
        Ok(transfer_conf_resp(&config_resp))
    }

    /// Publish config.
    /// If it fails, pay attention to err
    pub fn publish_config(
        &self,
        data_id: String,
        group: String,
        content: String,
    ) -> PyResult<bool> {
        let future = self.inner.publish_config(data_id, group, content, None);
        crate::block_on(future)
            .map_err(|nacos_err| PyRuntimeError::new_err(format!("{:?}", &nacos_err)))
    }

    /// Remove config.
    /// If it fails, pay attention to err
    pub fn remove_config(&self, data_id: String, group: String) -> PyResult<bool> {
        let future = self.inner.remove_config(data_id, group);
        crate::block_on(future)
            .map_err(|nacos_err| PyRuntimeError::new_err(format!("{:?}", &nacos_err)))
    }

    /// Add NacosConfigChangeListener callback func, which listen the config change.
    /// If it fails, pay attention to err
    #[pyo3(signature = (data_id, group, listener))]
    pub fn add_listener<'p>(
        &self,
        data_id: String,
        group: String,
        listener: Bound<'p, PyAny>, // PyFunction arg: <NacosConfigResponse>
    ) -> PyResult<()> {
        if !listener.is_callable() {
            return Err(PyErr::new::<PyValueError, _>(
                "Arg `listener` must be a callable",
            ));
        }
        let future = self.inner.add_listener(
            data_id,
            group,
            Arc::new(NacosConfigChangeListener {
                func: Arc::new(listener.into()),
            }),
        );
        crate::block_on(future)
            .map_err(|nacos_err| PyRuntimeError::new_err(format!("{:?}", &nacos_err)))?;
        Ok(())
    }

    /// Remove NacosConfigChangeListener callback func, but noop....
    /// The logic is not implemented internally, and only APIs are provided as compatibility.
    /// Users maybe do not need it? Not removing the listener is not a big problem, Sorry!
    #[pyo3(signature = (data_id, group, listener))]
    #[allow(unused_variables)]
    pub fn remove_listener<'p>(
        &self,
        data_id: String,
        group: String,
        listener: Bound<'p, PyAny>, // PyFunction arg: <NacosConfigResponse>
    ) -> PyResult<()> {
        Ok(())
    }
}

#[pyclass(module = "nacos_sdk_rust_binding_py")]
pub struct NacosConfigResponse {
    /// Namespace/Tenant
    #[pyo3(get)]
    pub namespace: String,
    /// DataId
    #[pyo3(get)]
    pub data_id: String,
    /// Group
    #[pyo3(get)]
    pub group: String,
    /// Content
    #[pyo3(get)]
    pub content: String,
    /// Content's Type; e.g. json,properties,xml,html,text,yaml
    #[pyo3(get)]
    pub content_type: String,
    /// Content's md5
    #[pyo3(get)]
    pub md5: String,
}

pub(crate) struct NacosConfigChangeListener {
    pub(crate) func: Arc<Py<PyAny>>,
}

impl nacos_sdk::api::config::ConfigChangeListener for NacosConfigChangeListener {
    fn notify(&self, config_resp: Arc<nacos_sdk::api::config::ConfigResponse>) {
        let ffi_conf_resp = transfer_conf_resp(&config_resp);

        // call PyFunction with args
        let _ = Python::attach(|py| -> PyResult<()> {
            let _ = self.func.call(py, (ffi_conf_resp,), None);
            Ok(())
        });
    }
}

pub(crate) fn transfer_conf_resp(
    config_resp: &nacos_sdk::api::config::ConfigResponse,
) -> NacosConfigResponse {
    NacosConfigResponse {
        namespace: config_resp.namespace().to_string(),
        data_id: config_resp.data_id().to_string(),
        group: config_resp.group().to_string(),
        content: config_resp.content().to_string(),
        content_type: config_resp.content_type().to_string(),
        md5: config_resp.md5().to_string(),
    }
}
