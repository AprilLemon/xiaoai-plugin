# xiaoai-plugin

xiaoai-plugin 是一个面向飞牛 NAS 的简化小爱音箱控制台。它参考了 [xiaomusic](https://github.com/hanxi/xiaomusic) 的核心思路，将复杂项目收敛为一个可维护的 FastAPI 服务和一个家庭音频控制台。

## 已实现能力

- 口令拦截，支持 `小爱同学播放歌曲关键词`、停止和下一首的解析
- B 站搜索，使用 yt-dlp 处理搜索结果和 B 站合集入口
- 本地音乐优先，搜索会先返回挂载音乐卷中的匹配音频
- 后台下载任务，默认将单集或合集转为 MP3 保存到音乐卷
- 下载完成后自动播放，音频先落入本地音乐卷，再向小米 Mina 服务发送本地 URL
- 持久化播放队列和黑名单，下一首会跳过被屏蔽内容
- 真正的小米扫码登录，轮询扫码状态并持久化 Mina token
- 响应式 OLED 控制室，包含当前设备、口令输入、搜索、下载和本地音频库
- Docker Compose 部署，音乐目录和配置目录均可由宿主机卷指定，访问端口可配置

## 快速启动

```bash
mkdir -p data/music data/conf
docker compose up -d --build
```

浏览器打开 `http://NAS_IP:58090`。可用 `.env` 覆盖部署参数。

```dotenv
MIWAVE_PORT=58090
MIWAVE_MUSIC_DIR=/volume1/docker/xiaoai-plugin/music
MIWAVE_CONF_DIR=/volume1/docker/xiaoai-plugin/conf
PUBLIC_BASE_URL=http://192.168.1.20:58090
XIAOMI_ACCOUNT=your-account@example.com
XIAOMI_PASSWORD=your-password
XIAOMI_DID=
```

### 飞牛简化部署

如果使用飞牛 Docker 的 Compose 项目，可以直接使用 `docker-compose.fn.yml`。镜像由 GitHub Actions 自动发布到 GHCR，这个文件只保留端口和两个数据目录。音箱访问地址在网页的“设置”中修改。

1. 在飞牛 Docker 中新建 Compose 项目
2. 粘贴下面的 Compose 内容
3. 修改音乐目录和配置目录
4. 点击拉取镜像并启动

```yaml
services:
  xiaoai-plugin:
    image: ghcr.io/aprillemon/xiaoai-plugin:latest
    container_name: xiaoai-plugin
    restart: always
    ports:
      - "58090:8090"
    volumes:
      - /飞牛音乐目录:/data/music
      - /飞牛配置目录:/data/conf
```

容器启动后，先在网页的“设置”中填写音箱访问地址，例如 `http://192.168.1.20:58090`。小爱音箱会通过这个地址读取 NAS 音频。扫码登录不需要填写小米账号和密码。首次扫码后，登录 token 会保存在配置目录，后续容器重启会自动复用。

首次发布后，如果 GHCR 中的镜像显示为私有，需要在 GitHub 仓库的 Packages 页面将 `xiaoai-plugin` 设置为 Public。飞牛即可直接拉取，不需要上传源码。

## 小米扫码登录与播放适配

页面中的扫码按钮会请求小米账号的真实二维码，并通过长轮询检查扫码结果。确认后，xiaoai-plugin 用 `passToken` 换取 `micoapi` 服务 token，保存到配置卷的 `.mi.token`，然后查询并选择小爱音箱。后续启动会优先复用这个 token，凭据失效时才使用可选的 `XIAOMI_ACCOUNT` 和 `XIAOMI_PASSWORD` 重新登录。

1. 打开页面，点击“扫码登录”并用小米 App 扫码
2. 页面收到确认结果后自动保存 token 和发现音箱
3. 以后重启优先复用 `data/conf/.mi.token`

如果账号启用了验证码或额外风控，二维码确认或 token 交换可能失败。此时可以配置 `XIAOMI_ACCOUNT` 和 `XIAOMI_PASSWORD` 作为重登录兜底。设置后，`/api/status` 会显示音箱连接状态，`/api/play` 会调用 Mina `remote/ubus` 播放入口。

生产部署时建议使用只读的配置文件或 NAS 的密钥管理功能，不要把 token 提交到 Git。

## API 约定

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/status` | 音箱状态、当前曲目、本地数量 |
| GET | `/api/settings` | 读取音箱访问地址 |
| PUT | `/api/settings` | 保存音箱访问地址 |
| GET | `/api/library` | 浏览或筛选本地音频 |
| POST | `/api/command` | 解析口令并返回建议动作 |
| POST | `/api/search` | 本地优先搜索 B 站内容 |
| POST | `/api/download` | 创建音频下载任务 |
| GET | `/api/jobs/{id}` | 查询下载任务 |
| POST | `/api/play` | 先下载远程内容，再播放本地音频 |
| POST | `/api/stop` | 停止当前播放 |
| POST | `/api/auth/qr` | 创建真实扫码登录二维码 |
| GET | `/api/auth/qr/{session_id}` | 轮询扫码状态并完成 token 交换 |
| GET | `/api/playback` | 查看队列和黑名单 |
| POST | `/api/queue` | 添加一条队列内容 |
| DELETE | `/api/queue/{id}` | 删除一条队列内容 |
| DELETE | `/api/queue` | 清空播放队列 |
| POST | `/api/blacklist` | 将标题或内容 ID 加入黑名单 |
| POST | `/api/next` | 保留队列内容直到下一项播放成功 |

## 合集与子集

当 B 站 URL 返回 playlist 结构时，下载器设置 `noplaylist=false`，按 `playlist_index` 写入同一目录。播放器接口会按结果顺序交给前端继续播放。对于 B 站动态合集和分页内容，建议先下载到本地后播放，避免远程 URL 过期。

## 开发与验证

```bash
python -m venv .venv
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8090
python -m pytest
```

本项目只提供学习和家庭自用的技术实现。使用 B 站内容时请遵守平台规则、版权要求和所在地区法律法规。
