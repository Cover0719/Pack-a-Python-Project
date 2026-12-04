import ast
import datetime
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
from collections import deque
from importlib.machinery import PathFinder
from pathlib import Path
try:
    import ctypes
except Exception:
    ctypes = None

from PyQt5.QtCore import Qt, QThread, QObject, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QFont, QFontDatabase, QIcon
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QProgressBar,
)

# 全局常量
def resolve_runtime_base_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        executable_path = Path(sys.executable).resolve()
        if executable_path.exists():
            return executable_path.parent
    return Path(__file__).resolve().parent


def resolve_runtime_resource_dir():
    if getattr(sys, "frozen", False):
        extraction_dir = getattr(sys, "_MEIPASS", None)
        if extraction_dir:
            return Path(extraction_dir).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def normalize_resource_target(target_path, include_leading_slash=True):
    normalized = str(target_path or "").strip().replace("\\", "/")
    normalized = normalized.strip()
    if not normalized:
        normalized = "assets"
    if include_leading_slash:
        if not normalized.startswith("/"):
            normalized = f"/{normalized.lstrip('/')}"
    else:
        normalized = normalized.lstrip("/")
    normalized = normalized.replace("//", "/")
    return normalized


def resolve_resource_target(target_path, same_directory):
    if not str(target_path or "").strip():
        return normalize_resource_target(same_directory, include_leading_slash=False)
    return normalize_resource_target(target_path, include_leading_slash=False)


BASE_DIR = resolve_runtime_base_dir()  # 项目根目录
RESOURCE_DIR = resolve_runtime_resource_dir()
FONTS_DIR = RESOURCE_DIR / "fonts"  # 打包资源字体目录
ASSETS_DIR = RESOURCE_DIR / "assets"  # 打包资源目录
DEFAULT_WINDOW_ICON = ASSETS_DIR / "package.ico"
ENTRY_SCRIPT_BUNDLE_DIR = "."
OUTPUT_PATH = Path(r"D:\output")  # 输出目录
DEFAULT_PACKAGE_NAME = "PackagedApp"
LOG_FILE = BASE_DIR / "assets" / "package_tool.log"  # 可写日志文件路径
WINDOW_WIDTH = 1280  # 窗口宽度
WINDOW_HEIGHT = 760  # 窗口高度
LOG_PANEL_WIDTH = 580  # 日志面板宽度
LIST_HEIGHT = 180  # 文件列表高度
TEXT_BOX_HEIGHT = 92  # 资源和日志显示框高度
BUTTON_COLOR = "#0f6cbd"
BUTTON_HOVER_COLOR = "#125fb7"
BUTTON_DISABLED_COLOR = "#9db7cb"
BUTTON_DISABLED_TEXT = "#eef4fa"
BACKGROUND_COLOR = "#f4f6fb"
TEXT_COLOR = "#1f2937"
BORDER_COLOR = "#d7dee8"
PANEL_RADIUS = 10
BUTTON_FONT_NAME = "Microsoft YaHei"
BUTTON_FONT_SIZE = 11
ICON_FONT_NAME = "IconFont"
ICON_FONT_SIZE = 16
LOG_FONT_NAME = "LogFont"
LOG_FONT_SIZE = 9
BODY_FONT_NAME = "Microsoft YaHei"
BODY_FONT_SIZE = 10

ICON_FONT_FILE = FONTS_DIR / "icon_font.ttf"
LOG_FONT_FILE = FONTS_DIR / "log_font.ttf"
BODY_FONT_FILE = FONTS_DIR / "body_font.ttf"


def get_time():  # 获取当前时间
    formatted_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return formatted_time


def format_log_message(message, level):  # 生成统一日志格式
    return f"[{get_time()}][{level}]: {message}"


def write_log(message, level, log_mode_f=1):  # 将步骤信息写入日志文件
    if log_mode_f == 0:
        return
    if log_mode_f == 1:
        log_message = format_log_message(message, level)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_message + "\n")
        return
    print("日志模式错误，无法写入日志。错误信息如下")
    print(f"message: {message}")
    print(f"Log_Mode_F: {log_mode_f}")


def load_custom_font(font_path, fallback_name):
    if font_path.exists():
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                return families[0]
    return fallback_name


def load_font_families():
    global ICON_FONT_NAME, LOG_FONT_NAME, BODY_FONT_NAME
    ICON_FONT_NAME = load_custom_font(ICON_FONT_FILE, ICON_FONT_NAME)
    LOG_FONT_NAME = load_custom_font(LOG_FONT_FILE, LOG_FONT_NAME)
    BODY_FONT_NAME = load_custom_font(BODY_FONT_FILE, BODY_FONT_NAME)


def ensure_runtime_dirs():  # 确保资源目录和输出目录存在
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.mkdir(exist_ok=True)
    if not LOG_FILE.exists():
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write(f"[{get_time()}][INFO]: 日志文件已初始化\n")
    write_log("资源目录与输出目录已准备就绪", "INFO")


ensure_runtime_dirs()


def strip_package_quotes(value):
    if value is None:
        return ""
    text = str(value).strip()
    while len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    return text


def parse_package_file(project_dir):
    project_dir = Path(project_dir)
    config_path = project_dir / ".package"
    if not config_path.exists():
        write_log(f"未发现 .package 配置文件: {config_path}", "INFO")
        return {}

    config = {}
    with open(config_path, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "#" in line:
                line = line.split("#", 1)[0].strip()
            if not line or "=" not in line:
                continue
            key, value = [part.strip() for part in line.split("=", 1)]
            key = key.strip()
            value = strip_package_quotes(value)
            if not key:
                continue
            if key == "add_file" and key in config:
                existing = config[key]
                if isinstance(existing, list):
                    existing.append(value)
                else:
                    config[key] = [existing, value]
            elif key in config:
                config[key] = value
            else:
                config[key] = value
    write_log(f"已读取 .package 配置文件: {config_path}", "INFO")
    return config


def resolve_project_relative_value(value, project_dir):
    project_dir = Path(project_dir)
    cleaned = strip_package_quotes(value).replace("\\", "/").strip()
    if not cleaned:
        return project_dir
    if cleaned.startswith("/"):
        cleaned = cleaned.lstrip("/")
    candidate = Path(cleaned)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    return candidate


def collect_python_files(project_dir):  # 扫描项目目录下的 Python 文件
    if not project_dir or not Path(project_dir).exists():
        write_log("项目目录不存在，无法扫描 Python 文件", "WARNING")
        return []
    project_dir = Path(project_dir)
    ignored_dirs = {
        ".git",
        ".idea",
        ".mypy_cache",
        ".pytest_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "env",
        "node_modules",
        "venv",
    }
    python_files = []

    def log_walk_error(error):
        write_log(f"无法扫描目录 {error.filename or project_dir}: {error}", "WARNING")

    for current_dir, directory_names, file_names in os.walk(
        project_dir,
        topdown=True,
        onerror=log_walk_error,
    ):
        directory_names[:] = sorted(
            name for name in directory_names if name.lower() not in ignored_dirs
        )
        python_files.extend(
            Path(current_dir) / name
            for name in file_names
            if name.lower().endswith(".py")
        )
    python_files = sorted(python_files, key=lambda p: str(p))
    write_log(f"已扫描到 {len(python_files)} 个 Python 文件", "INFO")
    return python_files


def find_project_site_packages(project_dir):
    project_dir = Path(project_dir)
    environment_roots = []
    if (project_dir / "pyvenv.cfg").is_file():
        environment_roots.append(project_dir)
    if project_dir.is_dir():
        environment_roots.extend(
            child
            for child in project_dir.iterdir()
            if child.is_dir() and (child / "pyvenv.cfg").is_file()
        )

    preferred_roots = [
        root
        for preferred_name in (".venv", "venv", "env")
        for root in environment_roots
        if root.name.lower() == preferred_name
    ]
    if preferred_roots:
        environment_root = preferred_roots[0]
    elif len(environment_roots) == 1:
        environment_root = environment_roots[0]
    elif environment_roots:
        write_log(
            "检测到多个项目虚拟环境，无法确定依赖来源；请将要打包的环境命名为 .venv、venv 或 env",
            "WARNING",
        )
        return None
    else:
        write_log("项目目录下未发现虚拟环境，将仅使用当前打包环境中的依赖", "INFO")
        return None

    windows_site_packages = environment_root / "Lib" / "site-packages"
    if windows_site_packages.is_dir():
        return windows_site_packages
    unix_site_package_dirs = sorted((environment_root / "lib").glob("python*/site-packages"))
    if unix_site_package_dirs:
        return unix_site_package_dirs[0]
    write_log(f"虚拟环境中未找到 site-packages: {environment_root}", "WARNING")
    return None


IMPORT_TO_DISTRIBUTION = {
    "attr": "attrs",
    "bs4": "beautifulsoup4",
    "Crypto": "pycryptodome",
    "cv2": "opencv-python",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "fitz": "PyMuPDF",
    "jwt": "PyJWT",
    "OpenSSL": "pyOpenSSL",
    "PIL": "Pillow",
    "serial": "pyserial",
    "skimage": "scikit-image",
    "sklearn": "scikit-learn",
    "win32api": "pywin32",
    "win32com": "pywin32",
    "yaml": "PyYAML",
}


def collect_imported_modules(entry_scripts):
    imported_modules = set()
    errors = []
    for script in entry_scripts:
        try:
            with tokenize.open(str(script)) as source_file:
                syntax_tree = ast.parse(source_file.read(), filename=str(script))
        except (OSError, SyntaxError, UnicodeError) as exc:
            errors.append(f"{script}: {exc}")
            continue

        for node in ast.walk(syntax_tree):
            if isinstance(node, ast.Import):
                imported_modules.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported_modules.add(node.module.split(".", 1)[0])
    return sorted(imported_modules), errors


def _is_site_packages_path(path):
    package_directory_names = {"site-packages", "dist-packages"}
    return any(part.lower() in package_directory_names for part in Path(path).parts)


def find_missing_imports(entry_scripts, project_dir, site_packages=None):
    imported_modules, errors = collect_imported_modules(entry_scripts)
    if errors:
        return [], errors

    search_paths = [str(Path(project_dir).resolve())]
    search_paths.extend(
        str(Path(script).resolve().parent)
        for script in entry_scripts
    )
    search_paths.extend(
        str(Path(path or os.getcwd()))
        for path in sys.path
        if not site_packages or not _is_site_packages_path(path or os.getcwd())
    )
    if site_packages:
        search_paths.append(str(site_packages))
    search_paths = list(dict.fromkeys(search_paths))

    standard_library = getattr(sys, "stdlib_module_names", set())
    builtins = set(sys.builtin_module_names)
    missing_modules = []
    for module_name in imported_modules:
        if module_name in standard_library or module_name in builtins:
            continue
        try:
            module_spec = PathFinder.find_spec(module_name, search_paths)
        except (ImportError, OSError, ValueError) as exc:
            errors.append(f"检查模块 {module_name} 时失败：{exc}")
            continue
        if module_spec is None:
            missing_modules.append(module_name)
    return missing_modules, errors


def find_project_python_executable(project_site_packages):
    if project_site_packages:
        for environment_root in Path(project_site_packages).parents:
            if not (environment_root / "pyvenv.cfg").is_file():
                continue
            executable = (
                environment_root / "Scripts" / "python.exe"
                if os.name == "nt"
                else environment_root / "bin" / "python"
            )
            if executable.is_file():
                return executable
            break
    if getattr(sys, "frozen", False):
        for executable_name in ("python", "python3"):
            executable = shutil.which(executable_name)
            if executable:
                return Path(executable)
        raise RuntimeError("找不到可用于安装依赖的外部 Python 解释器。")
    return Path(sys.executable)


def resolve_pyinstaller_command_prefix(project_dir, project_site_packages=None):
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    if project_site_packages is None and project_dir:
        project_site_packages = find_project_site_packages(project_dir)

    candidates = []
    errors = []

    def add_candidate(prefix):
        normalized = tuple(os.path.normcase(str(part)) for part in prefix)
        if normalized not in {
            tuple(os.path.normcase(str(part)) for part in candidate)
            for candidate in candidates
        }:
            candidates.append(prefix)

    if project_site_packages:
        try:
            project_python = find_project_python_executable(project_site_packages)
        except RuntimeError as exc:
            errors.append(str(exc))
        else:
            if Path(project_python).resolve() != Path(sys.executable).resolve():
                add_candidate([str(project_python)])

    for executable_name in ("py", "python", "python3"):
        executable = shutil.which(executable_name)
        if executable:
            prefix = [executable, "-3"] if executable_name == "py" else [executable]
            if Path(executable).resolve() != Path(sys.executable).resolve():
                add_candidate(prefix)

    for prefix in candidates:
        command = [*prefix, "-m", "PyInstaller", "--version"]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{prefix[0]}：{exc}")
            continue
        if result.returncode == 0:
            return prefix
        detail = (result.stderr or result.stdout).strip()
        if detail:
            errors.append(f"{prefix[0]}：{detail.splitlines()[-1]}")
        else:
            errors.append(f"{prefix[0]}：PyInstaller 检查退出码 {result.returncode}")

    if not candidates:
        errors.append("PATH 中未发现外部 Python 解释器。")
    raise RuntimeError(
        "冻结版程序无法找到可用的 Python/PyInstaller。"
        "请在项目虚拟环境或系统 Python 中安装 PyInstaller。\n"
        + "\n".join(errors)
    )


def expected_pyinstaller_output(project_name, output_dir, onefile):
    executable_name = f"{project_name}{'.exe' if os.name == 'nt' else ''}"
    if onefile:
        return Path(output_dir) / executable_name
    return Path(output_dir) / project_name / executable_name


def build_pip_install_command(python_executable, package_names):
    return [
        str(python_executable),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--quiet",
        *package_names,
    ]


def format_command_for_clipboard(command):
    formatter = subprocess.list2cmdline if os.name == "nt" else shlex.join
    return formatter([str(part) for part in command])


def create_windowed_stdio_runtime_hook(hook_dir):
    hook_path = Path(hook_dir) / "windowed_stdio_runtime_hook.py"
    hook_path.write_text(
        "import os\n"
        "import sys\n"
        "if sys.stdout is None:\n"
        "    sys.stdout = open(os.devnull, 'w')\n"
        "if sys.stderr is None:\n"
        "    sys.stderr = open(os.devnull, 'w')\n",
        encoding="utf-8",
    )
    return hook_path


def build_pyinstaller_command(entry_scripts, project_name, output_dir, icon_path=None, resources_path=None, onefile=False, fast_mode=False, hide_console=False, reduce_size=False, resource_entries=None, project_dir=None, runtime_hook_path=None, python_command_prefix=None):  # 构造 PyInstaller 打包命令
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    project_site_packages = (
        find_project_site_packages(project_dir)
        if project_dir
        else None
    )
    if python_command_prefix is None:
        python_command_prefix = resolve_pyinstaller_command_prefix(
            project_dir,
            project_site_packages,
        )
    command = [
        *python_command_prefix,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(output_dir),
        "--workpath",
        str(output_dir / "build"),
        "--specpath",
        str(output_dir / "spec"),
    ]
    if fast_mode or reduce_size:
        command.extend(["--log-level", "WARN"])
        command.extend(["--noupx"])
        command.extend(["--clean"])
    if reduce_size:
        command.extend(["--optimize", "2"])
        if sys.platform.startswith("linux"):
            command.append("--strip")
    if hide_console:
        command.append("--windowed")
    if onefile:
        command.append("--onefile")
    else:
        command.append("--onedir")
    command.extend(["--name", project_name])
    trusted_icon = Path(icon_path) if icon_path else DEFAULT_WINDOW_ICON
    if trusted_icon and trusted_icon.exists():
        command.extend(["--icon", str(trusted_icon)])
    if resource_entries:
        for source_path, target_path in resource_entries:
            source = Path(source_path)
            if source.exists():
                packaging_target = normalize_resource_target(target_path, include_leading_slash=False)
                command.extend(["--add-data", f"{source}{os.pathsep}{packaging_target}"])
    elif resources_path and Path(resources_path).exists():
        command.extend(["--add-data", f"{resources_path}{os.pathsep}resources"])
    if project_site_packages:
        command.extend(["--paths", str(project_site_packages)])
    if runtime_hook_path:
        command.extend(["--runtime-hook", str(runtime_hook_path)])
    command.extend([str(script) for script in entry_scripts])
    write_log(f"已生成打包命令: {' '.join(command)}", "INFO")
    return command


def run_pyinstaller(entry_scripts, project_dir, project_name, output_dir, icon_path=None, resources_path=None, onefile=False, fast_mode=False, log_emitter=None, progress_emitter=None, hide_console=False, reduce_size=False, resource_entries=None):  # 执行打包流程
    pyinstaller_scripts = [Path(script) for script in entry_scripts]
    if not pyinstaller_scripts:
        write_log("没有选择任何 Python 文件，打包已取消", "WARNING")
        return None
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    def emit_log(message, level="INFO"):
        write_log(message, level)
        if callable(log_emitter):
            log_emitter(format_log_message(message, level), level)

    last_progress = 0

    def emit_progress(value):
        nonlocal last_progress
        last_progress = max(last_progress, max(0, min(100, int(value))))
        if callable(progress_emitter):
            progress_emitter(last_progress)

    emit_progress(5)

    output_lines = deque(maxlen=2000)
    runtime_hook_dir = tempfile.TemporaryDirectory(prefix="packpython-runtime-hook-") if hide_console else None
    try:
        runtime_hook_path = (
            create_windowed_stdio_runtime_hook(runtime_hook_dir.name)
            if runtime_hook_dir is not None
            else None
        )
        command = build_pyinstaller_command(
            pyinstaller_scripts,
            project_name,
            output_dir,
            icon_path,
            resources_path,
            onefile,
            fast_mode=fast_mode,
            hide_console=hide_console,
            reduce_size=reduce_size,
            resource_entries=resource_entries,
            project_dir=project_dir,
            runtime_hook_path=runtime_hook_path,
        )
        emit_log(f"开始在项目目录 {project_dir} 中执行打包", "INFO")
        expected_output = expected_pyinstaller_output(
            project_name,
            output_dir,
            onefile,
        )
        try:
            previous_stat = expected_output.stat()
            previous_signature = (previous_stat.st_size, previous_stat.st_mtime_ns)
        except FileNotFoundError:
            previous_signature = None
        build_started_ns = time.time_ns()

        with subprocess.Popen(
            command,
            cwd=str(project_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        ) as process:
            for raw_line in process.stdout: # type: ignore
                if raw_line is None:
                    continue
                line = raw_line.rstrip()
                if not line:
                    continue
                output_lines.append(line)
                if "Analyzing" in line:
                    emit_progress(20)
                elif "Building EXE" in line or "Building COLLECT" in line or "Collecting" in line:
                    emit_progress(45)
                elif "Fixing" in line or "UPX" in line or "copying" in line.lower() or "adding" in line.lower():
                    emit_progress(70)
                elif "completed successfully" in line.lower() or "finished" in line.lower():
                    emit_progress(90)
                emit_log(line, "INFO")
            returncode = process.wait()
            completed_process = subprocess.CompletedProcess(command, returncode, stdout="\n".join(output_lines), stderr="")
    except (OSError, RuntimeError) as exc:
        emit_log(f"调用 PyInstaller 失败: {exc}", "ERROR")
        return None
    finally:
        if runtime_hook_dir is not None:
            runtime_hook_dir.cleanup()

    if completed_process.returncode == 0:
        try:
            output_stat = expected_output.stat()
        except FileNotFoundError:
            output_stat = None
        output_signature = (
            (output_stat.st_size, output_stat.st_mtime_ns)
            if output_stat is not None and expected_output.is_file()
            else None
        )
        output_is_new = (
            output_signature is not None
            and output_stat.st_mtime_ns >= build_started_ns
            and (previous_signature is None or output_signature != previous_signature)
        )
        if not output_is_new:
            error_message = (
                "PyInstaller 返回成功，但没有检测到本次生成的输出文件："
                f"{expected_output}"
            )
            completed_process = subprocess.CompletedProcess(
                command,
                1,
                stdout=completed_process.stdout,
                stderr=error_message,
            )

    if completed_process.returncode == 0:
        emit_progress(100)
        emit_log("打包已成功完成，输出目录已生成", "SUCCESS")
        if resource_entries:
            for source_path, relative_target in resource_entries:
                source = Path(source_path)
                if not source.exists():
                    continue
                normalized_relative = normalize_resource_target(relative_target, include_leading_slash=False)
                destination = output_dir / "dist" / project_name / normalized_relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    shutil.copytree(source, destination, dirs_exist_ok=True)
                else:
                    shutil.copy2(source, destination)
                emit_log(f"已复制资源：{source} -> {destination}", "INFO")
        return completed_process

    error_text = completed_process.stderr or completed_process.stdout or "未知打包错误"
    emit_log(f"打包失败: {error_text}", "ERROR")
    return completed_process


class PackagingWorker(QObject):  # 后台打包线程
    finished = pyqtSignal(object)
    log_signal = pyqtSignal(str, str)
    progress_signal = pyqtSignal(int)

    def __init__(self, entry_scripts, project_dir, project_name, output_dir, icon_path, resources_path, onefile, fast_mode=False, hide_console=False, reduce_size=False, resource_entries=None):
        super().__init__()
        self.entry_scripts = entry_scripts
        self.project_dir = project_dir
        self.project_name = project_name
        self.output_dir = output_dir
        self.icon_path = icon_path
        self.resources_path = resources_path
        self.onefile = onefile
        self.fast_mode = fast_mode
        self.hide_console = hide_console
        self.reduce_size = reduce_size
        self.resource_entries = resource_entries or []

    def run(self):  # 执行打包任务
        result = run_pyinstaller(
            self.entry_scripts,
            self.project_dir,
            self.project_name,
            self.output_dir,
            self.icon_path,
            self.resources_path,
            self.onefile,
            log_emitter=self.log_signal.emit,
            progress_emitter=self.progress_signal.emit,
            fast_mode=self.fast_mode,
            hide_console=self.hide_console,
            reduce_size=self.reduce_size,
            resource_entries=self.resource_entries,
        )
        self.finished.emit(result)


class DependencyInstallWorker(QObject):
    finished = pyqtSignal(bool, str)

    def __init__(self, command):
        super().__init__()
        self.command = command

    def run(self):
        try:
            result = subprocess.run(
                self.command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            self.finished.emit(False, f"无法启动依赖安装命令：{exc}")
            return

        output = "\n".join(
            part.strip()
            for part in (result.stdout, result.stderr)
            if part and part.strip()
        )
        self.finished.emit(result.returncode == 0, output)


class PackageGui(QMainWindow):  # 创建主界面窗口
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Python 项目打包助手")
        if DEFAULT_WINDOW_ICON.exists():
            self.setWindowIcon(QIcon(str(DEFAULT_WINDOW_ICON)))
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setFont(QFont(BODY_FONT_NAME, BODY_FONT_SIZE))
        self.project_dir = None
        self.detected_files = []
        self.selected_scripts = []
        self.icon_path = None
        self.resources_path = None
        self.output_dir = OUTPUT_PATH
        self.selected_resource_paths = []
        self.resource_entries = []
        self.packaging_thread = None
        self.packaging_worker = None
        self.dependency_install_thread = None
        self.dependency_install_worker = None
        self.dependency_install_packages = []
        self._build_ui()
        write_log("GUI 主窗口已创建", "INFO")
        self._append_log(format_log_message("GUI 主窗口已创建", "INFO"))

    def _build_ui(self):  # 创建界面控件
        self.setStyleSheet(
            f"""
            QMainWindow {{ background: {BACKGROUND_COLOR}; color: {TEXT_COLOR}; }}
            QWidget {{ font-family: '{BODY_FONT_NAME}'; }}
            QPushButton {{
                background: {BUTTON_COLOR};
                color: white;
                border: none;
                border-radius: {PANEL_RADIUS}px;
                padding: 8px 14px;
                min-height: 32px;
                font-weight: 500;
            }}
            QPushButton:hover {{ background: {BUTTON_HOVER_COLOR}; }}
            QPushButton:disabled {{ background: {BUTTON_DISABLED_COLOR}; color: {BUTTON_DISABLED_TEXT}; }}
            QLineEdit, QPlainTextEdit, QListWidget {{
                border: 1px solid {BORDER_COLOR};
                border-radius: 8px;
                padding: 6px;
                background: white;
            }}
            QProgressBar {{
                border: 1px solid {BORDER_COLOR};
                border-radius: 8px;
                text-align: center;
                background: white;
                color: {TEXT_COLOR};
            }}
            QProgressBar::chunk {{ background: {BUTTON_COLOR}; border-radius: 8px; }}
            QFrame {{ background: transparent; }}
            QLabel {{ color: #334155; }}
            """
        )

        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(10)

        self.splitter = QSplitter(Qt.Horizontal) # type: ignore
        self.splitter.setHandleWidth(8)
        self.splitter.setChildrenCollapsible(False)

        left_widget = QWidget(self)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        row1 = QHBoxLayout()
        select_project_btn = QPushButton("选择 Python 项目")
        select_project_btn.clicked.connect(self.select_project_dir)
        select_project_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        row1.addWidget(select_project_btn)
        self.project_path_label = QLabel("未选择项目")
        self.project_path_label.setWordWrap(True)
        row1.addWidget(self.project_path_label, 1)
        left_layout.addLayout(row1)

        row2 = QHBoxLayout()
        select_file_btn = QPushButton("选择要打包的 Python 文件")
        select_file_btn.clicked.connect(self.select_python_files)
        select_file_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        row2.addWidget(select_file_btn)
        self.file_count_label = QLabel("未选择打包文件")
        self.file_count_label.setWordWrap(True)
        row2.addWidget(self.file_count_label, 1)
        left_layout.addLayout(row2)

        file_frame = QFrame(self)
        file_frame.setFrameShape(QFrame.StyledPanel)
        file_frame_layout = QVBoxLayout(file_frame)
        file_frame_layout.addWidget(QLabel("已识别的 Python 文件"))
        self.file_list_widget = QListWidget()
        self.file_list_widget.setSelectionMode(QListWidget.MultiSelection)
        self.file_list_widget.itemDoubleClicked.connect(self.sync_python_file_selection)
        self.file_list_widget.setMinimumHeight(LIST_HEIGHT)
        self.file_list_widget.setMaximumHeight(LIST_HEIGHT)
        file_frame_layout.addWidget(self.file_list_widget)
        left_layout.addWidget(file_frame)

        icon_row = QHBoxLayout()
        icon_btn = QPushButton("选择图标文件")
        icon_btn.clicked.connect(self.select_icon_file)
        icon_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        icon_row.addWidget(icon_btn)
        self.icon_path_label = QLabel("未选择图标，将默认使用package.ico")
        self.icon_path_label.setWordWrap(True)
        self.icon_path_label.setFont(QFont(BODY_FONT_NAME, BODY_FONT_SIZE))
        icon_row.addWidget(self.icon_path_label, 1)
        left_layout.addLayout(icon_row)

        resource_row = QHBoxLayout()
        resource_btn = QPushButton("添加打包资源")
        resource_btn.clicked.connect(self.add_resource_entry)
        resource_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        resource_row.addWidget(resource_btn)
        self.resources_path_label = QLabel("未添加资源")
        self.resources_path_label.setWordWrap(True)
        resource_row.addWidget(self.resources_path_label, 1)
        left_layout.addLayout(resource_row)

        self.resources_panel = QWidget(self)
        resources_panel_layout = QHBoxLayout(self.resources_panel)
        resources_panel_layout.setContentsMargins(0, 0, 0, 0)
        resources_panel_layout.setSpacing(6)

        left_resources_widget = QWidget(self)
        left_resources_layout = QVBoxLayout(left_resources_widget)
        left_resources_layout.setContentsMargins(0, 0, 0, 0)
        left_resources_layout.addWidget(QLabel("电脑中的路径"))
        self.resource_source_list = QListWidget()
        self.resource_source_list.itemDoubleClicked.connect(self.edit_resource_entry)
        self.resource_source_list.setMinimumHeight(TEXT_BOX_HEIGHT)
        self.resource_source_list.setMaximumHeight(TEXT_BOX_HEIGHT)
        left_resources_layout.addWidget(self.resource_source_list)

        right_resources_widget = QWidget(self)
        right_resources_layout = QVBoxLayout(right_resources_widget)
        right_resources_layout.setContentsMargins(0, 0, 0, 0)
        right_resources_layout.addWidget(QLabel("打包项目中的相对路径"))
        self.resource_target_list = QListWidget()
        self.resource_target_list.itemDoubleClicked.connect(self.edit_resource_entry)
        self.resource_target_list.setMinimumHeight(TEXT_BOX_HEIGHT)
        self.resource_target_list.setMaximumHeight(TEXT_BOX_HEIGHT)
        right_resources_layout.addWidget(self.resource_target_list)

        resources_panel_layout.addWidget(left_resources_widget, 1)
        resources_panel_layout.addWidget(right_resources_widget, 1)
        left_layout.addWidget(self.resources_panel)

        output_row = QHBoxLayout()
        output_btn = QPushButton("选择输出目录")
        output_btn.clicked.connect(self.select_output_dir)
        output_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        output_row.addWidget(output_btn)
        self.output_path_label = QLabel(str(self.output_dir))
        self.output_path_label.setWordWrap(True)
        output_row.addWidget(self.output_path_label, 1)
        self.open_output_btn = QPushButton("打开输出目录")
        self.open_output_btn.clicked.connect(self.open_output_folder)
        output_row.addWidget(self.open_output_btn)
        self.clear_temp_btn = QPushButton("清除临时文件")
        self.clear_temp_btn.clicked.connect(self.clear_packaging_temp_files)
        self.clear_temp_btn.setToolTip("仅清除输出目录中的 build 和 spec 临时目录，不删除 dist 成品")
        output_row.addWidget(self.clear_temp_btn)
        left_layout.addLayout(output_row)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("打包名称："))
        self.project_name_input = QLineEdit(DEFAULT_PACKAGE_NAME)
        name_row.addWidget(self.project_name_input, 1)
        self.onefile_checkbox = QCheckBox("生成单文件")
        self.onefile_checkbox.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        name_row.addWidget(self.onefile_checkbox)
        self.fast_build_checkbox = QCheckBox("快速打包（跳过 UPX，降低日志级别）")
        self.fast_build_checkbox.setChecked(False)
        self.fast_build_checkbox.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        name_row.addWidget(self.fast_build_checkbox)
        left_layout.addLayout(name_row)

        options_row = QHBoxLayout()
        self.hide_console_checkbox = QCheckBox("隐藏命令行界面")
        self.hide_console_checkbox.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        self.hide_console_checkbox.setChecked(False)
        options_row.addWidget(self.hide_console_checkbox)
        self.reduce_size_checkbox = QCheckBox("减少包体积（优化、去除 UPX）")
        self.reduce_size_checkbox.setChecked(False)
        self.reduce_size_checkbox.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        options_row.addWidget(self.reduce_size_checkbox)
        options_row.addStretch(1)
        left_layout.addLayout(options_row)

        button_row = QHBoxLayout()
        self.start_btn = QPushButton("开始打包")
        self.start_btn.clicked.connect(self.start_packaging)
        self.start_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        button_row.addWidget(self.start_btn)
        log_btn = QPushButton("查看日志")
        log_btn.clicked.connect(self.open_log_file)
        log_btn.setFont(QFont(BUTTON_FONT_NAME, BUTTON_FONT_SIZE))
        button_row.addWidget(log_btn)
        left_layout.addLayout(button_row)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("打包进度: %p%")
        self.progress_bar.setVisible(False)
        left_layout.addWidget(self.progress_bar)

        log_widget = QWidget(self)
        log_layout = QVBoxLayout(log_widget)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(6)
        log_layout.addWidget(QLabel("打包日志"))
        self.log_text_view = QPlainTextEdit()
        self.log_text_view.setReadOnly(True)
        self.log_text_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_text_view.setMaximumBlockCount(3000)
        self.log_text_view.setPlaceholderText("日志内容会在这里显示")
        self.log_text_view.setFont(QFont(LOG_FONT_NAME, LOG_FONT_SIZE))
        log_layout.addWidget(self.log_text_view)

        self.splitter.addWidget(left_widget)
        self.splitter.addWidget(log_widget)
        self.splitter.setSizes([WINDOW_WIDTH - LOG_PANEL_WIDTH, LOG_PANEL_WIDTH])
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        root_layout.addWidget(self.splitter)

    def _append_log(self, message):  # 向日志面板追加内容
        hbar = self.log_text_view.horizontalScrollBar()
        vbar = self.log_text_view.verticalScrollBar()
        horizontal_value = hbar.value() # type: ignore
        at_bottom = vbar.value() == vbar.maximum() # type: ignore
        self.log_text_view.appendPlainText(message)
        hbar.setValue(horizontal_value) # type: ignore
        if at_bottom:
            self.log_text_view.verticalScrollBar().setValue(self.log_text_view.verticalScrollBar().maximum()) # type: ignore

    @pyqtSlot(int)
    def handle_progress(self, value):
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(max(self.progress_bar.value(), value))

    @pyqtSlot(str, str)
    def handle_log_message(self, message, level):  # 在主线程中更新日志面板
        self._append_log(message)

    def _apply_setting_value(self, setting_value):
        values = [part.strip() for part in str(setting_value).split(",") if part.strip()]
        if len(values) < 4:
            if len(values) == 3:
                self.onefile_checkbox.setChecked(values[0] == "1")
                self.fast_build_checkbox.setChecked(values[1] == "1")
                self.hide_console_checkbox.setChecked(values[2] == "1")
                self.reduce_size_checkbox.setChecked(False)
                write_log(f"配置中的 setting 参数仅包含 3 个值，已按兼容模式处理: {setting_value}", "WARNING")
                self._append_log(format_log_message(f"配置中的 setting 参数仅包含 3 个值，已按兼容模式处理: {setting_value}", "WARNING"))
                return
            write_log(f"配置中的 setting 参数格式无效: {setting_value}", "WARNING")
            return
        self.onefile_checkbox.setChecked(values[0] == "1")
        self.fast_build_checkbox.setChecked(values[1] == "1")
        self.hide_console_checkbox.setChecked(values[2] == "1")
        self.reduce_size_checkbox.setChecked(values[3] == "1")
        write_log(f"已根据 .package 中的 setting 参数更新打包设置: {setting_value}", "INFO")
        self._append_log(format_log_message(f"已根据 .package 中的 setting 参数更新打包设置: {setting_value}", "INFO"))

    def _apply_pack_file_selection(self, pack_file_value):
        names = [part.strip() for part in str(pack_file_value).split(";") if part.strip()]
        selected_paths = []
        for name in names:
            candidate = resolve_project_relative_value(name, self.project_dir)
            if candidate.exists():
                selected_paths.append(candidate)
        self.selected_scripts = selected_paths
        self.file_list_widget.clearSelection()
        self.file_list_widget.setCurrentRow(-1)
        for file_path in self.selected_scripts:
            try:
                relative_path = str(file_path.relative_to(self.project_dir))
            except ValueError:
                relative_path = str(file_path)
            for index in range(self.file_list_widget.count()):
                if self.file_list_widget.item(index).text() == relative_path: # type: ignore
                    self.file_list_widget.item(index).setSelected(True) # type: ignore
                    break
        self.file_count_label.setText(f"已选择 {len(self.selected_scripts)} 个文件")
        write_log(f"已从 .package 自动选择打包文件: {[str(path) for path in self.selected_scripts]}", "INFO")

    def _apply_add_file_entries(self, add_file_value):
        if isinstance(add_file_value, (list, tuple)):
            raw_entries = []
            for entry in add_file_value:
                if entry is None:
                    continue
                raw_entries.extend([part.strip() for part in str(entry).split(";") if part.strip()])
        else:
            raw_entries = [part.strip() for part in str(add_file_value).split(";") if part.strip()]

        added_entries = []
        for item in raw_entries:
            candidate = resolve_project_relative_value(item, self.project_dir)
            if not candidate.exists():
                write_log(f"未找到 .package 中的 add_file 资源: {candidate}", "WARNING")
                continue
            item_path = str(item).replace("\\", "/").strip()
            normalized_item = item_path.lstrip("/")
            relative_dir = str(Path(normalized_item).parent).replace("\\", "/").strip("/")
            if not relative_dir:
                relative_dir = "assets"
            added_entries.append((str(candidate), relative_dir))
        if added_entries:
            self.resource_entries = added_entries
            write_log(f"已从 .package 自动添加资源: {added_entries}", "INFO")
            self._append_log(format_log_message(f"已从 .package 自动添加资源: {added_entries}", "INFO"))
        self._refresh_resource_lists()

    def sync_python_file_selection(self, item):
        selected_items = self.file_list_widget.selectedItems()
        self.selected_scripts = [self.project_dir / selected_item.text() for selected_item in selected_items]
        self.file_count_label.setText(f"已选择 {len(self.selected_scripts)} 个文件")

    def _load_package_file_settings(self):
        if not self.project_dir or not self.project_dir.exists():
            return
        config_file = self.project_dir / ".package"
        if not config_file.exists():
            write_log(f"未发现项目配置文件 .package，路径为: {config_file}", "INFO")
            return
        config = parse_package_file(self.project_dir)
        if not config:
            return

        if not self.project_name_input.text().strip() or self.project_name_input.text().strip() == "my_app":
            self.project_name_input.setText(self.project_dir.name)

        path_value = config.get("path")
        if path_value:
            candidate = resolve_project_relative_value(path_value, self.project_dir)
            if candidate.exists() and candidate.is_dir():
                self.project_dir = candidate
                self.project_path_label.setText(str(self.project_dir))
                write_log(f"已根据 .package 中的 path 设定项目目录: {self.project_dir}", "INFO")

        self.detected_files = collect_python_files(self.project_dir)
        self.populate_file_listbox()

        pack_value = config.get("pack_file")
        if pack_value:
            self._apply_pack_file_selection(pack_value)

        add_value = config.get("add_file")
        if add_value:
            self._apply_add_file_entries(add_value)

        ico_value = config.get("ico_path")
        if ico_value:
            candidate = resolve_project_relative_value(ico_value, self.project_dir)
            if candidate.exists():
                self.icon_path = candidate
                self.icon_path_label.setText(str(candidate))
                write_log(f"已根据 .package 中的 ico_path 配置图标: {candidate}", "INFO")

        setting_value = config.get("setting")
        if setting_value:
            self._apply_setting_value(setting_value)

        reduce_size_value = config.get("reduce_size")
        if reduce_size_value is not None:
            self.reduce_size_checkbox.setChecked(str(reduce_size_value).strip().lower() in {"1", "true", "yes", "on"})

    def select_project_dir(self):  # 选择 Python 项目目录
        directory = QFileDialog.getExistingDirectory(self, "选择 Python 项目目录", str(BASE_DIR))
        if not directory:
            write_log("用户取消了项目目录选择", "INFO")
            return
        self.project_dir = Path(directory)
        self.project_path_label.setText(str(self.project_dir))
        if not self.project_name_input.text().strip() or self.project_name_input.text().strip() == "my_app":
            self.project_name_input.setText(self.project_dir.name)
        self.detected_files = collect_python_files(self.project_dir)
        self.populate_file_listbox()
        self._load_package_file_settings()
        write_log(f"已选择项目目录: {self.project_dir}", "INFO")
        self._append_log(format_log_message(f"已选择项目目录: {self.project_dir}", "INFO"))

    def populate_file_listbox(self):  # 将识别到的 Python 文件填充到列表框中
        self.file_list_widget.clear()
        for python_file in self.detected_files:
            relative_path = str(python_file.relative_to(self.project_dir))
            self.file_list_widget.addItem(relative_path)
        self.file_count_label.setText(f"已识别 {len(self.detected_files)} 个文件")

    def select_python_files(self):  # 从项目中选择要打包的 Python 文件
        if not self.project_dir:
            QMessageBox.warning(self, "提示", "请先选择一个 Python 项目目录")
            return
        selected_files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择要打包的 Python 文件",
            str(self.project_dir),
            "Python 文件 (*.py);;所有文件 (*.*)",
        )
        if not selected_files:
            write_log("用户取消了打包文件选择", "INFO")
            return
        self.selected_scripts = [Path(file_path) for file_path in selected_files]
        self.file_list_widget.clearSelection()
        self.file_list_widget.setCurrentRow(-1)
        for file_path in self.selected_scripts:
            try:
                relative_path = str(file_path.relative_to(self.project_dir))
            except ValueError:
                relative_path = str(file_path)
            for index in range(self.file_list_widget.count()):
                if self.file_list_widget.item(index).text() == relative_path: # type: ignore
                    self.file_list_widget.item(index).setSelected(True) # type: ignore
                    break
        self.file_count_label.setText(f"已选择 {len(self.selected_scripts)} 个文件")
        write_log(f"已选择打包文件: {self.selected_scripts}", "INFO")
        self._append_log(format_log_message(f"已选择打包文件: {self.selected_scripts}", "INFO"))

    def _confirm_packaging_contents(self):
        project_name = self.project_name_input.text().strip() or self.project_dir.name
        details = [
            f"项目目录：{self.project_dir}",
            f"打包名称：{project_name}",
            f"输出格式：{'单文件' if self.onefile_checkbox.isChecked() else '目录'}",
            "",
            f"Python 文件（{len(self.selected_scripts)}）：",
        ]
        details.extend(f"  {script}" for script in self.selected_scripts)
        details.extend(["", f"资源文件（{len(self.resource_entries)}）："])
        if self.resource_entries:
            for source_path, target_path in self.resource_entries:
                target_display = (
                    "主 Python 文件同级 (.)"
                    if target_path == ENTRY_SCRIPT_BUNDLE_DIR
                    else normalize_resource_target(target_path, include_leading_slash=True)
                )
                details.append(f"  {source_path} -> {target_display}")
        else:
            details.append("  无")

        dialog = QDialog(self)
        dialog.setWindowTitle("确认打包内容")
        dialog.setModal(True)
        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.addWidget(QLabel("请核对本次打包的 Python 文件和资源文件："))
        details_view = QPlainTextEdit()
        details_view.setReadOnly(True)
        details_view.setPlainText("\n".join(details))
        details_view.setMinimumSize(620, 320)
        dialog_layout.addWidget(details_view)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("开始打包")
        button_box.button(QDialogButtonBox.Cancel).setText("取消")
        button_box.button(QDialogButtonBox.Cancel).setDefault(True)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        dialog_layout.addWidget(button_box)
        return dialog.exec_() == QDialog.Accepted

    def _prompt_missing_dependencies(self, missing_modules, install_command):
        details = [
            "检测到当前检查环境缺少以下模块：",
            "",
        ]
        details.extend(
            f"{module}  (pip 包：{IMPORT_TO_DISTRIBUTION.get(module, module)})"
            for module in missing_modules
        )
        details.extend(
            [
                "",
                f"安装目标：{install_command[0]}",
            ]
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("发现缺失的 Python 库")
        dialog.setModal(True)
        dialog_layout = QVBoxLayout(dialog)
        details_view = QPlainTextEdit()
        details_view.setReadOnly(True)
        details_view.setPlainText("\n".join(details))
        details_view.setMinimumSize(620, 280)
        dialog_layout.addWidget(details_view)

        button_layout = QHBoxLayout()
        cancel_button = QPushButton("取消打包")
        install_button = QPushButton("尝试自动安装")
        copy_button = QPushButton("复制安装指令")
        button_layout.addWidget(cancel_button)
        button_layout.addStretch(1)
        button_layout.addWidget(install_button)
        button_layout.addWidget(copy_button)
        dialog_layout.addLayout(button_layout)

        selected_action = {"value": "cancel"}

        def select_action(action):
            selected_action["value"] = action
            dialog.accept()

        cancel_button.clicked.connect(dialog.reject)
        install_button.clicked.connect(lambda: select_action("install"))
        copy_button.clicked.connect(lambda: select_action("copy"))
        dialog.exec_()
        return selected_action["value"]

    def _start_dependency_install(self, command, package_names):
        self.start_btn.setEnabled(False)
        self.clear_temp_btn.setEnabled(False)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFormat("正在尝试安装缺失库...")
        self.progress_bar.setVisible(True)
        self.dependency_install_packages = package_names

        self.dependency_install_thread = QThread(self)
        self.dependency_install_worker = DependencyInstallWorker(command)
        self.dependency_install_worker.moveToThread(self.dependency_install_thread)
        self.dependency_install_thread.started.connect(self.dependency_install_worker.run)
        self.dependency_install_worker.finished.connect(self.on_dependency_install_finished)
        self.dependency_install_worker.finished.connect(self.dependency_install_thread.quit)
        self.dependency_install_worker.finished.connect(self.dependency_install_worker.deleteLater)
        self.dependency_install_thread.finished.connect(self.dependency_install_thread.deleteLater)
        self.dependency_install_thread.start()
        write_log(f"已启动依赖安装: {package_names}", "INFO")
        self._append_log(format_log_message(f"已启动依赖安装: {package_names}", "INFO"))

    @pyqtSlot(bool, str)
    def on_dependency_install_finished(self, succeeded, output):
        self.start_btn.setEnabled(True)
        self.clear_temp_btn.setEnabled(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("打包进度: %p%")
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)

        if succeeded:
            write_log(f"依赖安装完成: {self.dependency_install_packages}", "SUCCESS")
            self._append_log(
                format_log_message(f"依赖安装完成: {self.dependency_install_packages}", "SUCCESS")
            )
            self.start_packaging()
            return

        write_log("自动安装依赖失败", "ERROR")
        error_details = "\n".join(output.splitlines()[-40:]) if output else "pip 未提供错误详情。"
        QMessageBox.warning(
            self,
            "依赖安装失败",
            "自动安装未成功，本次打包已停止。\n\n"
            + error_details
            + "\n\n可再次开始打包并复制安装指令后手动执行。",
        )

    def select_icon_file(self):  # 选择打包图标文件
        icon_file, _ = QFileDialog.getOpenFileName(
            self,
            "选择图标文件",
            str(BASE_DIR / "assets"),
            "图标文件 (*.ico);;图片文件 (*.png *.jpg *.jpeg);;所有文件 (*.*)",
        )
        if not icon_file:
            write_log("用户取消了图标选择", "INFO")
            return
        selected_icon = Path(icon_file)
        self.icon_path = selected_icon
        self.icon_path_label.setText(str(self.icon_path))
        if DEFAULT_WINDOW_ICON.exists():
            self.setWindowIcon(QIcon(str(DEFAULT_WINDOW_ICON)))
        if sys.platform.startswith("win") and self.icon_path.suffix.lower() != ".ico":
            QMessageBox.information(
                self,
                "提示",
                "窗口图标已使用 assets/package.ico，Windows 可执行文件图标仍需 .ico 文件。",
            )
            write_log(f"已选择图标文件: {self.icon_path}，窗口图标使用默认 package.ico。", "WARNING")
        else:
            write_log(f"已选择图标文件: {self.icon_path}", "INFO")
        self._append_log(format_log_message(f"已选择图标文件: {self.icon_path}", "INFO"))

    def _refresh_resource_lists(self):
        self.resource_source_list.clear()
        self.resource_target_list.clear()
        same_directory = ENTRY_SCRIPT_BUNDLE_DIR
        for source_path, target_path in self.resource_entries:
            self.resource_source_list.addItem(source_path)
            if target_path == same_directory:
                target_display = "与主 Python 文件同级"
            elif target_path == ".":
                target_display = "项目根目录 (.)"
            else:
                target_display = normalize_resource_target(target_path, include_leading_slash=True)
            self.resource_target_list.addItem(target_display)
        if self.resource_entries:
            self.resources_path_label.setText(f"已添加 {len(self.resource_entries)} 个资源")
        else:
            self.resources_path_label.setText("未添加资源")

    def add_resource_entry(self):  # 添加打包资源并指定在项目中的相对路径
        resource_file, _ = QFileDialog.getOpenFileName(
            self,
            "选择要打包的资源文件",
            str(BASE_DIR),
            "所有文件 (*.*)",
        )
        if not resource_file:
            write_log("用户取消了资源添加", "INFO")
            return

        selected_resource = Path(resource_file)
        dialog = QDialog(self)
        dialog.setWindowTitle("确认资源路径")
        dialog.setModal(True)
        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.addWidget(QLabel("当前选择的文件路径："))
        source_label = QLabel(str(selected_resource))
        source_label.setWordWrap(True)
        dialog_layout.addWidget(source_label)
        same_directory = ENTRY_SCRIPT_BUNDLE_DIR
        dialog_layout.addWidget(QLabel("请输入在打包项目中的相对路径（留空表示与主 Python 文件同级）："))
        target_input = QLineEdit("/assets")
        target_input.setPlaceholderText(f"留空时使用：{same_directory}")
        dialog_layout.addWidget(target_input)
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        dialog_layout.addWidget(button_box)

        if dialog.exec_() != QDialog.Accepted:
            write_log("用户取消了资源确认", "INFO")
            return

        relative_target = resolve_resource_target(target_input.text(), same_directory)

        self.resource_entries.append((str(selected_resource), relative_target))
        self._refresh_resource_lists()
        write_log(f"已添加资源: {selected_resource} -> {relative_target}", "INFO")
        self._append_log(format_log_message(f"已添加资源: {selected_resource} -> {relative_target}", "INFO"))

    def edit_resource_entry(self, item):
        resource_index = self.resource_source_list.row(item)
        if resource_index < 0:
            resource_index = self.resource_target_list.row(item)
        if resource_index < 0 or resource_index >= len(self.resource_entries):
            return

        source_path, target_path = self.resource_entries[resource_index]
        same_directory = ENTRY_SCRIPT_BUNDLE_DIR
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑打包资源")
        dialog.setModal(True)
        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.addWidget(QLabel(f"资源文件：\n{source_path}"))
        dialog_layout.addWidget(QLabel("打包后的相对目录（留空表示与主 Python 文件同级）："))
        target_input = QLineEdit()
        if target_path not in {".", same_directory}:
            target_input.setText(normalize_resource_target(target_path, include_leading_slash=True))
        target_input.setPlaceholderText(f"留空时使用：{same_directory}")
        dialog_layout.addWidget(target_input)
        remove_checkbox = QCheckBox("从资源列表中删除此资源")
        dialog_layout.addWidget(remove_checkbox)
        button_box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        dialog_layout.addWidget(button_box)

        if dialog.exec_() != QDialog.Accepted:
            return
        if remove_checkbox.isChecked():
            self.resource_entries.pop(resource_index)
            write_log(f"已从资源列表删除: {source_path}", "INFO")
            self._append_log(format_log_message(f"已从资源列表删除: {source_path}", "INFO"))
        else:
            new_target = resolve_resource_target(target_input.text(), same_directory)
            self.resource_entries[resource_index] = (source_path, new_target)
            write_log(f"已更新资源打包目录: {source_path} -> {new_target}", "INFO")
            self._append_log(format_log_message(f"已更新资源打包目录: {source_path} -> {new_target}", "INFO"))
        self._refresh_resource_lists()

    def select_output_dir(self):  # 选择打包输出目录
        output_dir = QFileDialog.getExistingDirectory(self, "选择打包输出目录", str(OUTPUT_PATH))
        if not output_dir:
            write_log("用户取消了输出目录选择", "INFO")
            return
        self.output_dir = Path(output_dir)
        self.output_path_label.setText(str(self.output_dir))
        write_log(f"已选择输出目录: {self.output_dir}", "INFO")
        self._append_log(format_log_message(f"已选择输出目录: {self.output_dir}", "INFO"))

    def start_packaging(self):  # 开始执行打包流程
        if not self.project_dir:
            QMessageBox.critical(self, "错误", "请先选择项目目录")
            return
        selected_items = self.file_list_widget.selectedItems()
        if selected_items:
            self.selected_scripts = [self.project_dir / item.text() for item in selected_items]
        if not self.selected_scripts:
            QMessageBox.critical(self, "错误", "请至少选择一个要打包的 Python 文件")
            return

        site_packages = find_project_site_packages(self.project_dir)
        missing_modules, dependency_errors = find_missing_imports(
            self.selected_scripts,
            self.project_dir,
            site_packages,
        )
        if dependency_errors:
            QMessageBox.warning(
                self,
                "依赖检查失败",
                "无法可靠检查所选 Python 文件的依赖，请先修复或检查这些文件：\n\n"
                + "\n".join(dependency_errors),
            )
            return
        if missing_modules:
            package_names = sorted(
                {
                    IMPORT_TO_DISTRIBUTION.get(module, module)
                    for module in missing_modules
                },
                key=str.lower,
            )
            try:
                python_executable = find_project_python_executable(site_packages)
            except RuntimeError as exc:
                QMessageBox.warning(self, "缺少 Python 解释器", str(exc))
                return
            install_command = build_pip_install_command(
                python_executable,
                package_names,
            )
            action = self._prompt_missing_dependencies(
                missing_modules,
                install_command,
            )
            if action == "copy":
                command_text = format_command_for_clipboard(install_command)
                QApplication.clipboard().setText(command_text)
                QMessageBox.information(
                    self,
                    "已复制安装指令",
                    "安装指令已复制到剪贴板，本次打包已取消。\n\n"
                    "请在终端执行指令并重新开始打包。",
                )
                write_log("已复制缺失依赖安装指令，本次打包已取消", "INFO")
                return
            if action == "install":
                self._start_dependency_install(install_command, package_names)
                return
            write_log("用户取消了缺失依赖的打包流程", "INFO")
            return

        if not self._confirm_packaging_contents():
            return
        project_name = self.project_name_input.text().strip() or self.project_dir.name
        onefile = self.onefile_checkbox.isChecked()
        reduce_size = self.reduce_size_checkbox.isChecked()
        self.start_btn.setEnabled(False)
        self.clear_temp_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)

        self.packaging_thread = QThread(self)
        self.packaging_worker = PackagingWorker(
            self.selected_scripts,
            self.project_dir,
            project_name,
            self.output_dir,
            self.icon_path,
            self.resources_path,
            onefile,
            fast_mode=self.fast_build_checkbox.isChecked(),
            hide_console=self.hide_console_checkbox.isChecked(),
            reduce_size=reduce_size,
            resource_entries=self.resource_entries,
        )
        self.packaging_worker.moveToThread(self.packaging_thread)
        self.packaging_thread.started.connect(self.packaging_worker.run)
        self.packaging_worker.log_signal.connect(self.handle_log_message)
        self.packaging_worker.progress_signal.connect(self.handle_progress)
        self.packaging_worker.finished.connect(self.on_packaging_finished)
        self.packaging_worker.finished.connect(self.packaging_thread.quit)
        self.packaging_worker.finished.connect(self.packaging_worker.deleteLater)
        self.packaging_thread.finished.connect(self.packaging_thread.deleteLater)
        self.packaging_thread.start()
        write_log("已启动后台打包线程", "INFO")
        self._append_log(format_log_message("已启动后台打包线程", "INFO"))

    @pyqtSlot(object)
    def on_packaging_finished(self, result):  # 处理打包任务结束
        self.start_btn.setEnabled(True)
        self.clear_temp_btn.setEnabled(True)
        if result is None:
            self.progress_bar.setVisible(False)
            QMessageBox.critical(self, "打包失败", "打包过程未完成，请查看日志")
            return
        if result.returncode == 0:
            message_box = QMessageBox(self)
            message_box.setIcon(QMessageBox.Information)
            message_box.setWindowTitle("成功")
            message_box.setText(f"项目已打包成功，输出目录：{self.output_dir}")
            open_button = message_box.addButton("打开输出目录", QMessageBox.AcceptRole)
            close_button = message_box.addButton("关闭", QMessageBox.RejectRole)
            message_box.exec_()
            if message_box.clickedButton() == open_button:
                self.open_output_folder()
        else:
            self.progress_bar.setVisible(False)
            QMessageBox.critical(self, "打包失败", "打包过程返回了错误，请查看日志")

    def open_output_folder(self):
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(self.output_dir))
            elif sys.platform.startswith("darwin"):
                subprocess.run(["open", str(self.output_dir)], check=False)
            else:
                subprocess.run(["xdg-open", str(self.output_dir)], check=False)
        except Exception as exc:
            write_log(f"打开输出目录失败: {exc}", "WARNING")
            QMessageBox.warning(self, "提示", f"无法打开输出目录：{exc}")

    def clear_packaging_temp_files(self):
        output_root = self.output_dir.resolve()
        temporary_paths = [output_root / "build", output_root / "spec"]
        existing_paths = [
            path for path in temporary_paths if path.exists() or path.is_symlink()
        ]
        if not existing_paths:
            QMessageBox.information(self, "清除临时文件", "输出目录中没有可清除的临时目录。")
            return

        confirmation = QMessageBox(self)
        confirmation.setIcon(QMessageBox.Warning)
        confirmation.setWindowTitle("清除打包临时文件")
        confirmation.setText("确认清除以下临时目录？")
        confirmation.setInformativeText(
            "\n".join(f"- {path}" for path in existing_paths)
            + "\n\n不会删除 dist 目录或已生成的程序。"
        )
        clear_button = confirmation.addButton("清除", QMessageBox.AcceptRole)
        cancel_button = confirmation.addButton("取消", QMessageBox.RejectRole)
        confirmation.setDefaultButton(cancel_button)
        confirmation.setEscapeButton(cancel_button)
        confirmation.exec_()
        if confirmation.clickedButton() != clear_button:
            return

        removed_paths = []
        failures = []
        for path in existing_paths:
            if path.parent != output_root or path.name not in {"build", "spec"}:
                failures.append(f"{path}（路径不在允许清理范围内）")
                continue
            if path.is_symlink():
                failures.append(f"{path}（符号链接，已保留）")
                continue
            if not path.is_dir():
                failures.append(f"{path}（不是目录，已保留）")
                continue
            try:
                shutil.rmtree(path)
            except OSError as exc:
                failures.append(f"{path}（{exc}）")
                write_log(f"清理临时目录失败: {path}: {exc}", "ERROR")
            else:
                removed_paths.append(path)
                write_log(f"已清理打包临时目录: {path}", "INFO")

        if failures:
            QMessageBox.warning(
                self,
                "清理未完成",
                "部分临时目录未能清除：\n" + "\n".join(failures),
            )
        else:
            QMessageBox.information(
                self,
                "清理完成",
                "已清除以下临时目录：\n" + "\n".join(str(path) for path in removed_paths),
            )

    def open_log_file(self):  # 打开日志文件以便查看
        try:
            if sys.platform.startswith("win"):
                os.startfile(LOG_FILE)
            else:
                subprocess.run(["xdg-open", str(LOG_FILE)], check=False)
        except Exception as exc:
            write_log(f"打开日志文件失败: {exc}", "WARNING")
            QMessageBox.warning(self, "提示", f"无法直接打开日志文件：{exc}")


def main():  # 程序入口
    # 在 Windows 上设置 AppUserModelID，可以帮助任务栏显示正确的图标
    if sys.platform.startswith("win") and ctypes is not None:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Cover0719.PackPython")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    load_font_families()
    app.setFont(QFont(BODY_FONT_NAME, BODY_FONT_SIZE))
    # 优先在已打包（frozen）环境下使用 exe 自身图标，保证任务栏/窗口显示一致
    if getattr(sys, "frozen", False):
        try:
            exe_icon = QIcon(sys.executable)
            if not exe_icon.isNull():
                app.setWindowIcon(exe_icon)
            else:
                if DEFAULT_WINDOW_ICON.exists():
                    app.setWindowIcon(QIcon(str(DEFAULT_WINDOW_ICON)))
        except Exception:
            if DEFAULT_WINDOW_ICON.exists():
                app.setWindowIcon(QIcon(str(DEFAULT_WINDOW_ICON)))
    else:
        if DEFAULT_WINDOW_ICON.exists():
            app.setWindowIcon(QIcon(str(DEFAULT_WINDOW_ICON)))
    window = PackageGui()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()