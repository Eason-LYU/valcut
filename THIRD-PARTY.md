# 第三方组件与来源 · Third-party notices

- [Python 3.12.10 Windows embeddable](https://www.python.org/downloads/release/python-31210/) 及标准库的许可文本位于 runtime/LICENSE.txt。
- NumPy 2.2.6、opencv-python-headless 4.12.0.88 和 ONNX Runtime 1.22.1 的许可证和第三方声明随其运行文件保留在 runtime 内。
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) PP-OCRv5 Mobile 中文检测和识别模型由 [RapidOCR](https://modelscope.cn/models/RapidAI/RapidOCR) 提供 ONNX 版本。许可文本见 tools/vlm/LICENSE-PaddleOCR.txt。
- [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/5090ef288) Windows Vulkan 推理引擎，版本 b13710，许可证见 tools/vlm/LICENSE-llama.txt 和 LICENSE-LLVM-OpenMP。
- [FFmpeg 和 ffprobe 9.1 Essentials](https://www.gyan.dev/ffmpeg/builds/) 以独立可执行文件原样随包提供，适用 GPL v3。版本、构建配置和许可证见 tools/ffmpeg-9.1-essentials_build 下的 README.txt 与 LICENSE。[对应 FFmpeg 源码](https://github.com/FFmpeg/FFmpeg/tree/74e4393595)。
- 可选下载的 [Qwen3-VL](https://modelscope.cn/models/unsloth/Qwen3-VL-8B-Instruct-GGUF) 和 [Gemma 4](https://modelscope.cn/models/unsloth/gemma-4-12b-it-GGUF) 量化文件由 Unsloth 提供，分别适用其模型许可。安装包和 Git 源码均不包含这些权重及其视觉投影文件。
- 安装程序使用 [NSIS](https://nsis.sourceforge.io/) 制作。

The installer includes Python and its standard library, NumPy, OpenCV, ONNX Runtime, PP-OCRv5 Mobile via RapidOCR, the llama.cpp Vulkan engine and separate FFmpeg and ffprobe executables. The entries above link to the upstream projects, FFmpeg source and the license files distributed in runtime and tools. The optional Qwen and Gemma weights and vision projectors are downloaded separately from ModelScope and retain their own model terms. The installer is built with NSIS.

## 发布核对 · Distribution checks

- 本仓库根目录的 LICENSE 适用于 VALCUT 的原创代码。依赖清单 [dependencies.sha256](dependencies.sha256) 记录随包运行时文件的哈希。请保留上游许可与声明，勿将第三方程序重新签为 VALCUT。
- FFmpeg 套件的构建信息、外部库版本和来源记录在 tools/ffmpeg-9.1-essentials_build/README.txt。OpenCV 还包含独立的视频解码 DLL，详见 runtime/cv2/LICENSE-3RD-PARTY.txt。发布者需核验实际二进制、构建脚本、所用库及对应源代码的可获得性。上游链接和校验值不能单独证明符合所有分发条件。
- Python 与 NumPy 附带 Microsoft Visual C++ 运行库，包括 vcruntime140、vcruntime140_1 和 msvcp140。核查 [Microsoft 运行库分发条件](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files)及签名服务对系统库的处理后再申请开源签名。

The root LICENSE covers original VALCUT code. Preserve upstream notices and signatures for the runtime files pinned in dependencies.sha256. Check the exact corresponding source, build scripts and libraries for the FFmpeg executables and the separate OpenCV video DLL before distribution. The FFmpeg build README and OpenCV third-party notices identify the upstream components. Hashes and source links alone do not establish compliance. Check eligibility for distributing the Microsoft runtime DLLs shipped by Python and NumPy and confirm how the chosen signing provider treats system libraries.
