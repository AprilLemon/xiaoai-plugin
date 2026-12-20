# MiWave

MiWave 是一个面向飞牛 NAS 的简化小爱音箱控制台。它参考了 [xiaomusic](https://github.com/hanxi/xiaomusic) 的核心思路，将复杂项目收敛为一个可维护的 FastAPI 服务和一个 iOS 风格的深色控制台。

## 已实现能力

- 口令拦截，支持 `小爱同学播放歌曲关键词`、停止、上一首和下一首的解析
- B 站搜索，使用 yt-dlp 处理搜索结果和 B 站合集入口
- 本地音乐优先，搜索会先返回挂载音乐卷中的匹配音频
- 后台下载任务，默认将单集或合集转为 MP3 保存到音乐卷
- 下载完成后自动播放，音频先落入本地音乐卷，再向小米 Mina 服务发送本地 URL
- 持久化播放队列和黑名单，下一首会跳过被屏蔽内容
- 扫码登录入口，生成小米登录二维码和授权提示
- 响应式 iOS 风格控制台，包含当前设备、口令输入、搜索、下载和本地收藏
- Docker Compose 部署，音乐目录和配置目录均可由宿主机卷指定，访问端口可配置

## 快速启动

```bash
mkdir -p data/music data/conf
docker compose up -d --build
```

浏览器打开 `http://NAS_IP:58090`。可用 `.env` 覆盖部署参数。

```dotenv
MIWAVE_PORT=58090
MIWAVE_MUSIC_DIR=/volume1/docker/miwave/music
MIWAVE_CONF_DIR=/volume1/docker/miwave/conf
PUBLIC_BASE_URL=http://192.168.1.20:58090
XIAOMI_ACCOUNT=your-account@example.com
XIAOMI_PASSWORD=your-password
XIAOMI_DID=
```

## 小米登录与播放适配

页面中的扫码按钮会生成小米账号登录入口。首次部署通过 `XIAOMI_ACCOUNT` 和 `XIAOMI_PASSWORD` 完成一次登录，`miservice-fork` 会把 Mina token 保存到配置卷，后续重启自动复用登录态并发现设备。

1. 部署环境提供小米账号和密码
2. MiWave 自动登录、保存 token、查询设备列表

如果账号启用了验证码或额外风控，首次登录可能失败，需要在受信任网络中完成登录后保留配置卷。设置变量后重启容器，`/api/status` 会显示音箱已连接，`/api/play` 会调用 Mina `remote/ubus` 播放入口。

生产部署时建议使用只读的配置文件或 NAS 的密钥管理功能，不要把 token 提交到 Git。

## API 约定

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/status` | 音箱状态、当前曲目、本地数量 |
| POST | `/api/command` | 解析口令并返回建议动作 |
| POST | `/api/search` | 本地优先搜索 B 站内容 |
| POST | `/api/download` | 创建音频下载任务 |
| GET | `/api/jobs/{id}` | 查询下载任务 |
| POST | `/api/play` | 先下载远程内容，再播放本地音频 |
| POST | `/api/stop` | 停止当前播放 |
| POST | `/api/auth/qr` | 创建扫码登录二维码 |
| GET | `/api/playback` | 查看队列和黑名单 |
| POST | `/api/blacklist` | 将标题或内容 ID 加入黑名单 |
| POST | `/api/next` | 跳过黑名单内容并播放下一项 |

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
