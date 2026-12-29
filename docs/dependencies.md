Python 3.12，后端及构建版本见 uv.lock，前端以 Node 22 + npm 和 frontend/package-lock.json 为准。SQLite 使用标准库。命令行使用 argparse。离线环境缺少 Typer、Tailwind 和 TanStack Query，使用标准库、CSS 和 fetch。可选语音依赖与模型不在基础安装中。

本轮构建环境为 Apple Silicon、Python 3.12.14、uv 0.14.0、Node 22.22.2、npm 10.9.7。受网络限制，本机 Python 环境通过缓存中的轮包离线安装，uv.lock 已通过一致性检查。前端锁定已缓存的 Mac ARM64 依赖，npm ci 在本机安装验证通过。尚未在另一台 Mac 验证从网络全新安装。

远程同步依赖系统 Git，集成测试使用 Git 2.54.0。无需 GitHub SDK，不在应用内保存访问令牌。

v1.3 可选语音输入使用本机 FFmpeg 与 whisper.cpp 的 whisper-cli，默认以 CPU 执行。此 Mac 上的 Metal 初始化因分配失败无法完成。data/models/ 下使用符号链接复用已有的多语言 large-v3-turbo 和 Silero VAD 模型，未下载或提交权重。依赖不可用时保留文字输入和要点练习。
