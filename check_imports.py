import os
import ast

PROJECT_DIR = r"D:\Avadhut\study\MP 5th sem\final\smart-cctv\smart-cctv"
MAIN_FILE = os.path.join(PROJECT_DIR, "main.py")

def get_imports(file_path):
    imports = []
    with open(file_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module
            for n in node.names:
                imports.append((module, n.name))
        elif isinstance(node, ast.Import):
            for n in node.names:
                # For 'import module', we treat it as module only, no function
                imports.append((n.name, None))
    return imports

def check_function(module_file, func_name):
    if not os.path.exists(module_file):
        return False
    if func_name is None:
        return True  # Just module exists
    with open(module_file, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            return True
    return False

def main():
    imports = get_imports(MAIN_FILE)
    if not imports:
        print("⚠ No imports found in main.py")
        return
    print(f"Found imports in main.py:\n{imports}\n")

    for module, func in imports:
        module_file = os.path.join(PROJECT_DIR, f"{module}.py")
        if os.path.exists(module_file):
            exists = check_function(module_file, func)
            if exists:
                print(f"✅ '{func or '[module]'}' exists in '{module}.py'")
            else:
                print(f"❌ '{func}' NOT found in '{module}.py'")
        else:
            print(f"❌ Module file '{module}.py' does not exist")

if __name__ == "__main__":
    main()
