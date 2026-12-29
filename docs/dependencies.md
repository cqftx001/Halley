Python 3.12，后端及构建版本见 uv.lock，前端以 Node 22 + npm 和 frontend/package-lock.json 为准。SQLite 使用标准库。命令行使用 argparse。离线环境缺少 Typer、Tailwind 和 TanStack Query，使用标准库、CSS 和 fetch。可选语音依赖与模型不在基础安装中。

本轮构建环境为 Apple Silicon、Python 3.12.14、uv 0.14.0、Node 22.22.2、npm 10.9.7。受网络限制，本机 Python 环境通过缓存中的轮包离线安装，uv.lock 已通过一致性检查。前端锁定已缓存的 Mac ARM64 依赖，npm ci 在本机安装验证通过。尚未在另一台 Mac 验证从网络全新安装。

远程同步依赖系统 Git，集成测试使用 Git 2.54.0。无需 GitHub SDK，不在应用内保存访问令牌。

## 语音设备与验证

使用本机 FFmpeg、whisper.cpp 的 whisper-cli 和多语言 large-v3-turbo。data/models/ 通过符号链接复用已有模型和可选的 Silero VAD。无需提交权重。

默认自动模式先允许 GPU，由 whisper-cli 决定可用后端。如果进程失败、超时或无法读取输出，清除本轮结果的影响，用独立文件名加 -ng 再跑一次 CPU。正常完成但识别为空时提示重新录音。偏好设置可选择「仅 CPU」，保存后从下一段生效。scripts/spike_asr.py 默认自动，可加 --mode cpu。实测摘要中的 auto 表示允许加速，不能证明实际用了 Metal。cpu 表示仅 CPU，cpu_fallback 表示自动尝试失败后用 CPU 完成。

2026-12-29 在当前 Mac 的受限执行环境，用 3 秒非语音对照检查实际 whisper-cli。自动模式日志显示 Metal 申请 7,680,000 字节缓冲区失败，进程退出码 134。仅 CPU 退出码 0，空转写符合对照预期。应用自动路径最终提示未识别到语音。以上仅验证受限环境的设备路径。普通桌面会话中的 Metal 可用性及真人语音耗时尚未验证，无法据此断定机器显存不足。
