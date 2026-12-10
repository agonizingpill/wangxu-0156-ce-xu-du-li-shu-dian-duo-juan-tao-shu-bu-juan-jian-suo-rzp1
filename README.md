# 册续 · 独立书店多卷套书补卷检索

独立书店处理顾客已持有套书的缺卷。采购员按书系决定是否允许跨印次装帧补齐，查看逐卷库存，出票前复核在售状态和版次关系。

## 启动

```sh
python3 -m app demo
python3 -m unittest -q
docker compose up --build --wait
```

API 默认监听 `127.0.0.1:19915`。本地 CLI 操作通过 `python3 -m app commands --role operator` 查看。
服务端使用 Python 3.11.2 标准库。SQLite 持久化、HTTP 调用、权限及备份流程见 [运行文档](docs/operating.md)。
演示账号及登录方式见 [角色说明](docs/roles.md)。

## 业务记录

- **套书书系**。书系定义完整卷号及语言，退休书系不再补配。写入 `register-series`，查询 `list-series`，操作 `retire-series`, `series-volumes`。
- **装帧版次**。装帧高度、材质、印年构成版次指纹；书系与版次共同决定可用性。写入 `register-edition`，查询 `list-edition`，操作 `edition-availability`, `withdraw-edition`。
- **卷册货位**。卷号不能越界，实体货位库存和停售共同过滤候选。写入 `receive-volume`，查询 `list-stock`，操作 `adjust-volume`, `stock-options`。
- **跨版许可**。跨版许可仅单向，实物尺寸与装帧相同才能进入补卷候选。写入 `bind-editions`，查询 `list-compat`，操作 `compatible-editions`, `revoke-relation`。
- **试配会领样**。一场试配会按席号逐席发样，轮询取舍让各获准版次均衡到场，避免总发排序最前的版次；领样时实时复核许可，撤回后余席只发仍获准版次，已领席位保留当时版次且同席重试不重复占席。写入 `open-fitting`，查询 `list-fitting`，操作 `claim-sample`, `fitting-results`。
- **补卷订单**。逐卷按原版、同仓与可售量分配，缺卷数量独立统计，许可或库位状态即时生效。写入 `open-order`，查询 `list-order`，操作 `calculate-replacement`。

## CLI 示例

```sh
python3 -m app seed
python3 -m app call calculate-replacement --role viewer --body '{"record_id": "o1"}'
python3 -m app call revoke-relation --role admin --body '{"record_id": "c1", "expected": 1}'
python3 -m app call calculate-replacement --role viewer --body '{"record_id": "o1"}'
```

示例记录和验证命令在 `fixtures/`、`tests/`。授权边界和动作返回的记录版次均可从 HTTP 响应核查。
