# Python 项目打包助手

## 功能说明

- 选择一个 Python 项目目录。
- 自动扫描目录中的 Python 文件，并在界面中展示。
- 双击已识别的 Python 文件可选中或取消选中。
- 开始打包前会显示 Python 文件、资源文件及打包目标供确认。
- 可选择图标文件与资源目录。
- 资源目标目录留空时会放到主 Python 文件同级；双击资源列表可编辑目标目录或勾选删除。
- 输出目录旁提供打开目录和清除临时文件按钮；清理仅删除 `build`、`spec`，保留 `dist` 成品。
- 使用 PyInstaller 将项目打包为目录或单文件输出。
- 扫描会跳过虚拟环境和常见构建缓存；界面日志仅保留最近 3000 行，完整日志仍写入文件。

## 使用前准备

1. 安装依赖：
   - `pip install -r requirements.txt`
2. 运行主程序：
   - `python main.py`

## 打包项目依赖

- 将项目虚拟环境放在项目根目录（目录名使用 `.venv`、`venv` 或 `env`），打包时会自动把其中的 `site-packages` 加入 PyInstaller 搜索路径。
- Windows 下可用该环境对应的解释器安装依赖，例如：`.\.venv\Scripts\python.exe -m pip install requests`。
- 如果在 Python 交互提示符（`>>>`）中看到 `SyntaxError`，先输入 `exit()` 返回命令提示符，再运行上述安装命令。`pip install ...` 是终端命令，不是 Python 语句。
- 用 `python -m pip install requests` 可确保安装到 `python` 对应的解释器；打包环境与项目虚拟环境应使用相同 Python 版本。
- 启用“隐藏命令行界面”时，运行时会为缺失的标准输出/错误流设置安全空流，避免程序或依赖调用 `print`/写日志时报 `NoneType.write`。

## 输出说明

- 打包结果默认输出到 `D:\output` 目录。
- 你也可以修改脚本中的 `OUTPUT_PATH` 常量。

## 便捷使用

- 可以运行release中的打包好的实例，也可以运行main.py
另外，可以搭配.package文件便捷打包，详见.package.example文件
