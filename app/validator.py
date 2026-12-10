"""Т1: проверка конфигурации пайплайна (YAML).

Корректный конфиг — словарь с ключом stages: непустой список уникальных
имён этапов из допустимого набора.
"""
import yaml

ALLOWED_STAGES = {"build", "test", "lint", "security", "package", "deploy"}


def validate_config(text: str) -> dict:
    errors: list[str] = []
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return {"valid": False, "stages": [], "errors": [f"Ошибка синтаксиса YAML: {exc}"]}

    if not isinstance(data, dict) or "stages" not in data:
        return {"valid": False, "stages": [], "errors": ["Нет ключа stages"]}

    stages = data["stages"]
    if not isinstance(stages, list) or not stages:
        return {"valid": False, "stages": [], "errors": ["stages должен быть непустым списком"]}

    names = [str(s) for s in stages]
    unknown = [s for s in names if s not in ALLOWED_STAGES]
    if unknown:
        errors.append(f"Неизвестные этапы: {', '.join(unknown)}")
    if len(set(names)) != len(names):
        errors.append("Этапы повторяются")
    return {"valid": not errors, "stages": names, "errors": errors}
