# secret.json文件格式说明

## 整体结构样例

```json
{
    "gpt": {
        "base_url": "",
        "api_key": ""
    }
}
```
或

```json
{
    "azure_gpt": {
        "azure_endpoint": "",
        "api_version": "",
        "api_key": ""
    }
}
```

## 一些字段说明

- `azure_gpt`与`gpt`配置其中一个即可，若都有配置，则取用`azure_gpt`

- `azure_gpt`和`gpt`各参数在工程中的用法可参考[微软的相关文档](https://learn.microsoft.com/en-us/azure/ai-services/openai/how-to/switching-endpoints)

- `gpt.base_url`，选填，若不填则将使用openai原始的api地址
