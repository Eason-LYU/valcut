# Code signing policy

**当前状态**　截至 v1.8.0，GitHub 安装包和 VALCUT.exe 未签名。尚未获得 SignPath Foundation 批准。校验值用于比对文件，无法证明发布者身份。

## 审核与发布

- [Eason-LYU](https://github.com/Eason-LYU) 是项目维护者，负责代码提交、外部贡献审核和逐次发布批准。维护者需在代码仓库和签名服务上使用多因素认证。
- 外部贡献需经维护者审核。发布前检查源码、依赖来源、工作流及安装脚本。通过 [Windows 构建](https://github.com/Eason-LYU/valcut/actions/workflows/windows.yml) 追溯到具体提交。工作流只产出未签名的测试包。
- 待签名服务批准后，每次签名需人工确认。签名范围限本项目构建的程序及安装包，保留第三方文件原有签名。先签主程序，重新打包，再签安装包。核验签名后生成最终 SHA-256。
- 只从[正式发布页](https://github.com/Eason-LYU/valcut/releases)获取发布文件。签名状态和发布者以具体版本说明为准。数据处理见[隐私说明](PRIVACY.md)。

## English

**Status**　Releases through v1.8.0 are unsigned. SignPath Foundation approval has not been granted. Checksums compare files and do not establish publisher identity.

[Eason-LYU](https://github.com/Eason-LYU) is the maintainer, committer, reviewer and release approver. Maintainers must use multi-factor authentication for repository and signing access. External changes require review. Inspect source, dependencies, workflow and installer changes before approving a release. Trace the build to its commit in [Windows CI](https://github.com/Eason-LYU/valcut/actions/workflows/windows.yml). CI generates unsigned test builds only.

When signing becomes available, every signing request will need manual approval. Only VALCUT binaries built from the reviewed source and the resulting installer are in scope. Preserve third-party signatures. Sign the app before packaging, sign the final installer, verify signatures and then compute the release checksums. Check [release notes](https://github.com/Eason-LYU/valcut/releases) for per-version status and publisher information. See the [privacy policy](PRIVACY.md).
