import sys
import json
import hashlib
import argparse
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple, Set
import re
from datetime import datetime

USER_AGENT = "prism-modpack-changelog-fetcher/1.0 (github.com/rislaed)"
MODRINTH_API = "https://api.modrinth.com/v2"


def http_request(url: str, method: str = "GET", data: Optional[bytes] = None) -> Any:
	"""Выполняет HTTP-запрос к API Modrinth с необходимыми заголовками."""
	req = urllib.request.Request(
		url,
		data=data,
		headers={
			"User-Agent": USER_AGENT,
			"Content-Type": "application/json",
			"Accept": "application/json"
		},
		method=method
	)
	try:
		with urllib.request.urlopen(req, timeout=30) as resp:
			raw_body = resp.read().decode("utf-8")
			if not raw_body:
				return None
			return json.loads(raw_body)
	except urllib.error.HTTPError as err:
		err_body = err.read().decode("utf-8", errors="ignore")
		print(f"[!] Ошибка HTTP {err.code} для {url}: {err_body}", file=sys.stderr)
		return None
	except Exception as ex:
		print(f"[!] Ошибка сети для {url}: {ex}", file=sys.stderr)
		return None


def detect_instance_info(instance_path: Path) -> Tuple[Optional[str], Optional[str], str]:
	"""
	Определяет версию Minecraft, загрузчик модов и имя модпака.
	"""
	pack_json = instance_path / "mmc-pack.json"
	instance_cfg = instance_path / "instance.cfg"
	mc_version = None
	loader = None
	pack_name = instance_path.name

	if instance_cfg.is_file():
		try:
			with open(instance_cfg, "r", encoding="utf-8", errors="ignore") as f:
				for line in f:
					if line.startswith("name="):
						cfg_name = line.strip().split("name=", 1)[1].strip()
						if cfg_name:
							pack_name = cfg_name
						break
		except Exception as ex:
			print(f"[!] Не удалось прочитать instance.cfg: {ex}", file=sys.stderr)

	if pack_json.is_file():
		try:
			with open(pack_json, "r", encoding="utf-8") as f:
				data = json.load(f)
			components = data.get("components", [])
			for comp in components:
				uid = comp.get("uid", "")
				ver = comp.get("version") or comp.get("cachedVersion")
				if uid == "net.minecraft":
					mc_version = ver
				elif uid == "net.neoforged":
					loader = "neoforge"
				elif uid == "net.minecraftforge":
					loader = "forge"
				elif uid == "net.fabricmc.fabric-loader":
					loader = "fabric"
				elif uid == "org.quiltmc.quilt-loader":
					loader = "quilt"
		except Exception as ex:
			print(f"[!] Не удалось прочитать mmc-pack.json: {ex}", file=sys.stderr)

	return mc_version, loader, pack_name


def sanitize_folder_name(name: str) -> str:
	"""Очищает строку для использования в качестве имени папки в Windows."""
	sanitized = re.sub(r'[<>:"/\\|?*]', "-", name)
	sanitized = re.sub(r"\s+", " ", sanitized)
	return sanitized.strip(" .")


def compute_sha512(file_path: Path) -> str:
	"""Вычисляет хэш SHA-512 для указанного jar-файла."""
	hasher = hashlib.sha512()
	with open(file_path, "rb") as f:
		while chunk := f.read(65536):
			hasher.update(chunk)
	return hasher.hexdigest()


def chunk_list(items: List[Any], chunk_size: int):
	"""Разбивает список на порции заданного размера."""
	for i in range(0, len(items), chunk_size):
		yield items[i:i + chunk_size]


def fetch_installed_versions(hashes: List[str]) -> Dict[str, Any]:
	"""
	Запрашивает информацию об установленных версиях по их sha512 хэшам.
	POST /v2/version_files
	"""
	results = {}
	for batch in chunk_list(hashes, 80):
		payload = json.dumps({
			"hashes": batch,
			"algorithm": "sha512"
		}).encode("utf-8")
		data = http_request(f"{MODRINTH_API}/version_files", method="POST", data=payload)
		if isinstance(data, dict):
			results.update(data)
	return results


def fetch_updates(
	hashes: List[str],
	loader: str,
	game_version: str,
	channel: str = "release"
) -> Dict[str, Any]:
	"""
	Запрашивает актуальные версии для списка хэшей.
	POST /v2/version_files/update
	"""
	results = {}
	version_types = ["release"]
	if channel == "beta":
		version_types = ["release", "beta"]
	elif channel == "alpha":
		version_types = ["release", "beta", "alpha"]

	for batch in chunk_list(hashes, 80):
		req_body: Dict[str, Any] = {
			"hashes": batch,
			"algorithm": "sha512",
			"loaders": [loader],
			"game_versions": [game_version]
		}
		if channel != "all":
			req_body["version_types"] = version_types

		payload = json.dumps(req_body).encode("utf-8")
		data = http_request(f"{MODRINTH_API}/version_files/update", method="POST", data=payload)
		if isinstance(data, dict):
			results.update(data)
	return results


def fetch_projects(project_ids: List[str]) -> Dict[str, Any]:
	"""
	Запрашивает информацию о проектах (title, slug) по списку ID.
	GET /v2/projects?ids=[...]
	"""
	results = {}
	for batch in chunk_list(project_ids, 50):
		ids_param = json.dumps(batch)
		url = f"{MODRINTH_API}/projects?ids={urllib.parse.quote(ids_param)}"
		data = http_request(url, method="GET")
		if isinstance(data, list):
			for proj in data:
				pid = proj.get("id")
				if pid:
					results[pid] = proj
	return results


def fetch_project_versions(
	project_id_or_slug: str,
	loader: str,
	game_version: str
) -> List[Any]:
	"""
	Получает все версии проекта для заданного загрузчика и версии игры.
	GET /v2/project/{id}/version?loaders=[...]&game_versions=[...]
	"""
	loaders_param = urllib.parse.quote(json.dumps([loader]))
	game_vers_param = urllib.parse.quote(json.dumps([game_version]))
	url = f"{MODRINTH_API}/project/{project_id_or_slug}/version?loaders={loaders_param}&game_versions={game_vers_param}"
	data = http_request(url, method="GET")
	if isinstance(data, list):
		return data
	return []


def fetch_version_by_id(version_id: str) -> Optional[Dict[str, Any]]:
	"""Получает объект конкретной версии по её ID."""
	url = f"{MODRINTH_API}/version/{version_id}"
	data = http_request(url, method="GET")
	if isinstance(data, dict):
		return data
	return None


def get_primary_file(version_obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
	"""Определяет основной исполняемый jar-файл версии."""
	files = version_obj.get("files", [])
	if not files:
		return None
	for f in files:
		if f.get("primary"):
			return f
	for f in files:
		if f.get("filename", "").endswith(".jar"):
			return f
	return files[0]


def download_file(url: str, dest_path: Path, expected_sha512: Optional[str] = None) -> bool:
	"""Скачивает файл с проверкой SHA-512."""
	req = urllib.request.Request(
		url,
		headers={"User-Agent": USER_AGENT}
	)
	try:
		with urllib.request.urlopen(req, timeout=60) as resp:
			with open(dest_path, "wb") as f:
				hasher = hashlib.sha512() if expected_sha512 else None
				while chunk := resp.read(65536):
					f.write(chunk)
					if hasher:
						hasher.update(chunk)
		if expected_sha512 and hasher:
			actual_hash = hasher.hexdigest().lower()
			if actual_hash != expected_sha512.lower():
				print(f"[!] Внимание: хэш SHA-512 не совпал для {dest_path.name}", file=sys.stderr)
		return True
	except Exception as ex:
		print(f"[!] Ошибка скачивания {dest_path.name} ({url}): {ex}", file=sys.stderr)
		return False


def normalize_changelog_headings(changelog: str) -> str:
	"""
	Корректирует уровни заголовков в ченджлоге, чтобы они начинались минимум с H4 (####),
	сохраняя строгую иерархию документа:
	## Название мода
	### Версия
	#### Заголовок из ченджлога
	"""
	lines = changelog.splitlines()
	normalized = []
	for line in lines:
		m = re.match(r"^(#{1,6})\s+(.*)$", line)
		if m:
			hashes, title = m.groups()
			new_level = min(6, len(hashes) + 3)
			normalized.append(f"{'#' * new_level} {title}")
		else:
			normalized.append(line)
	return "\n".join(normalized).strip()


def is_likely_mc_version(v_str: str) -> bool:
	"""Проверяет, не является ли строка обозначением версии Minecraft (например, 1.21.1, 1.20.1)."""
	return bool(re.match(r"^(?:mc)?1\.(?:1[0-9]|2[0-9])(?:\.\d+)?$", v_str.strip(), re.I))


def clean_mod_version_tuple(v_str: str, mc_version: Optional[str] = None) -> Tuple[int, ...]:
	"""
	Очищает строку версии от указания Minecraft и загрузчика, возвращая числовой кортеж
	для точного семантического сравнения версий.
	Например: '1.21.1-5.3.6-NeoForge' -> (5, 3, 6).
	"""
	s = v_str
	if mc_version:
		s = re.sub(r"(?i)(?:mc)?\b" + re.escape(mc_version) + r"\b", "", s)
	s = re.sub(r"(?i)\b(?:mc)?1\.(?:1[0-9]|2[0-9])(?:\.\d+)?\b", "", s)
	s = re.sub(r"(?i)\b(neoforge|forge|fabric|quilt|mc\d+)\b", "", s)

	matches = re.findall(r"\d+(?:\.\d+)+", s)
	if matches:
		nums = re.findall(r"\d+", matches[0])
		return tuple(int(n) for n in nums)
	nums = re.findall(r"\d+", s)
	return tuple(int(n) for n in nums) if nums else (0,)


def parse_version_heading(line: str, mc_version: Optional[str] = None) -> Optional[str]:
	"""
	Определяет, является ли строка заголовком конкретной версии в кумулятивном ченджлоге.
	Возвращает найденный номер версии (например, '5.3.6' или '0.15.7') либо None.
	"""
	line_clean = line.strip()
	if not line_clean:
		return None

	header_match = re.match(r"^(#{1,6})\s+(.*)$", line_clean)
	is_header = bool(header_match)
	content = header_match.group(2).strip() if header_match else line_clean

	content = re.sub(r"^[\*\_\[\(\s]+|[\*\_\]\)\s\:]+$", "", content)

	non_version_keywords = [
		"client", "server", "proxy", "fixes", "fixed", "features", "added", "changed",
		"removed", "deprecated", "what's changed", "whats changed", "new contributors",
		"full changelog", "dependencies", "requirements", "notes", "known issues",
		"breaking changes", "translations", "compatibility", "compats", "configuration",
		"config", "items", "blocks", "entities"
	]
	lower = content.lower()
	if any(lower == kw or lower.startswith(kw + " ") or lower.startswith(kw + ":") for kw in non_version_keywords):
		return None

	if is_likely_mc_version(content):
		return None

	if not is_header:
		if not re.match(r"^(?:v(?:ersion)?\.?\s*|\bRelease\s+|[a-zA-Z0-9_\-\s]+?\s+v?)?\d+(?:\.\d+)+", content, re.I):
			return None

	v_tuple = clean_mod_version_tuple(content, mc_version=mc_version)
	if v_tuple != (0,):
		# Извлекаем красивую строковую форму версии
		matches = re.findall(r"\d+(?:\.\d+)+", content)
		if matches:
			return matches[0]
		return ".".join(str(n) for n in v_tuple)
	return None


def extract_version_sections(
	changelog_text: str,
	mc_version: Optional[str] = None
) -> List[Tuple[Optional[str], str]]:
	"""
	Разбивает текст кумулятивного ченджлога на секции по версиям.
	Возвращает список кортежей вида (метка_версии, текст_секции).
	"""
	lines = changelog_text.splitlines()
	sections: List[Tuple[Optional[str], List[str]]] = []
	cur_tag = None
	cur_lines = []

	for line in lines:
		v_tag = parse_version_heading(line, mc_version=mc_version)
		if v_tag:
			if cur_tag is not None or any(l.strip() for l in cur_lines):
				sections.append((cur_tag, cur_lines))
			cur_tag = v_tag
			cur_lines = []
		else:
			cur_lines.append(line)

	if cur_tag is not None or any(l.strip() for l in cur_lines):
		sections.append((cur_tag, cur_lines))

	result = []
	for tag, l_list in sections:
		text = "\n".join(l_list).strip()
		result.append((tag, text))

	return result


def build_mod_changelog_blocks(
	mod_item: Dict[str, Any],
	mc_version: str
) -> List[Tuple[str, str]]:
	"""
	Формирует список пар (номер_версии_для_заголовка, текст_ченджлога) для мода,
	отсекая старые версии и вычленяя только нужные изменения из кумулятивных логов.
	"""
	cur_ver_str = mod_item["current_version"]
	new_ver_str = mod_item["new_version"]
	versions_list = mod_item["versions"]

	cur_tuple = clean_mod_version_tuple(cur_ver_str, mc_version)
	new_tuple = clean_mod_version_tuple(new_ver_str, mc_version)

	output_blocks: List[Tuple[str, str]] = []

	# Случай 1: На Modrinth опубликован только один объект версии (или их мало),
	# но внутри ченджлога автор упаковал кумулятивный список нескольких промежуточных релизов (как в Oh The Trees You'll Grow)
	if len(versions_list) == 1:
		single_ver = versions_list[0]
		vnum = single_ver.get("version_number") or single_ver.get("name")
		raw_cl = single_ver.get("changelog", "").strip()
		sections = extract_version_sections(raw_cl, mc_version)
		tagged_sections = [s for s in sections if s[0] is not None and not is_likely_mc_version(s[0])]

		if len(tagged_sections) >= 2:
			intro_text = sections[0][1] if sections and sections[0][0] is None else ""
			is_first = True
			for stag, stext in tagged_sections:
				s_tuple = clean_mod_version_tuple(stag, mc_version)
				# Отсекаем все, что меньше либо равно установленной версии
				if cur_tuple != (0,) and s_tuple <= cur_tuple:
					break
				if new_tuple != (0,) and s_tuple > new_tuple:
					continue

				content = stext
				if is_first and intro_text:
					content = f"{intro_text}\n\n{content}".strip()
					is_first = False

				output_blocks.append((stag, content))

			if output_blocks:
				return output_blocks

	# Случай 2: Каждая версия из списка может содержать внутри себя копию всего общего ченджлога (как в Chat Heads или Colorwheel)
	for ver in versions_list:
		vnum = ver.get("version_number") or ver.get("name")
		raw_cl = ver.get("changelog", "").strip()
		if not raw_cl:
			output_blocks.append((vnum, "*Описание изменений отсутствует.*"))
			continue

		v_tuple = clean_mod_version_tuple(vnum, mc_version)

		sections = extract_version_sections(raw_cl, mc_version)
		tagged_sections = [s for s in sections if s[0] is not None and not is_likely_mc_version(s[0])]

		matched_section = None
		for stag, stext in tagged_sections:
			if clean_mod_version_tuple(stag, mc_version) == v_tuple:
				matched_section = stext
				break

		if matched_section is not None:
			intro_text = sections[0][1] if sections and sections[0][0] is None else ""
			final_text = f"{intro_text}\n\n{matched_section}".strip() if intro_text else matched_section
			output_blocks.append((vnum, final_text))
		else:
			if tagged_sections and cur_tuple != (0,):
				retained_lines = []
				for stag, stext in tagged_sections:
					s_tuple = clean_mod_version_tuple(stag, mc_version)
					if s_tuple <= cur_tuple:
						break
					retained_lines.append(f"#### {stag}\n\n{stext}")
				if retained_lines:
					output_blocks.append((vnum, "\n\n".join(retained_lines).strip()))
				else:
					output_blocks.append((vnum, raw_cl))
			else:
				output_blocks.append((vnum, raw_cl))

	return output_blocks


def resolve_dependencies(
	versions_to_check: List[Dict[str, Any]],
	installed_project_ids: Set[str],
	loader: str,
	game_version: str,
	channel: str = "release"
) -> List[Dict[str, Any]]:
	"""
	Находит все новые обязательные (required) зависимости, которых нет в текущей сборке.
	Возвращает список версий зависимостей для скачивания.
	"""
	resolved_dependencies: List[Dict[str, Any]] = []
	known_projects = set(installed_project_ids)

	queue: List[Tuple[Dict[str, Any], str]] = []
	for v in versions_to_check:
		mod_title = v.get("name") or v.get("version_number") or "Мод"
		queue.append((v, mod_title))

	while queue:
		cur_v, required_by = queue.pop(0)
		deps = cur_v.get("dependencies", [])
		for dep in deps:
			if dep.get("dependency_type") != "required":
				continue

			dep_proj_id = dep.get("project_id")
			dep_ver_id = dep.get("version_id")

			if dep_proj_id and dep_proj_id in known_projects:
				continue

			dep_version_obj = None
			if dep_ver_id:
				dep_version_obj = fetch_version_by_id(dep_ver_id)
			elif dep_proj_id:
				proj_vers = fetch_project_versions(dep_proj_id, loader, game_version)
				for pv in proj_vers:
					vtype = pv.get("version_type", "release")
					if channel == "release" and vtype != "release":
						continue
					dep_version_obj = pv
					break

			if dep_version_obj:
				actual_proj_id = dep_version_obj.get("project_id") or dep_proj_id
				if actual_proj_id:
					known_projects.add(actual_proj_id)

				resolved_dependencies.append({
					"version": dep_version_obj,
					"required_by": required_by,
					"project_id": actual_proj_id
				})
				queue.append((dep_version_obj, dep_version_obj.get("name") or str(actual_proj_id)))

	return resolved_dependencies


def check_and_download_updates(
	instance_dir: Path,
	output_root: Path,
	channel: str = "release",
	custom_loader: Optional[str] = None,
	custom_game_version: Optional[str] = None,
	include_disabled: bool = False,
	skip_download: bool = False
) -> Path:
	"""
	Основная логика поиска обновлений, сборки ченджлогов и скачивания файлов и зависимостей.
	"""
	mc_version, loader, pack_name = detect_instance_info(instance_dir)
	if custom_game_version:
		mc_version = custom_game_version
	if custom_loader:
		loader = custom_loader

	if not mc_version or not loader:
		raise ValueError(
			f"Не удалось определить версию Minecraft ({mc_version}) или загрузчик ({loader}). "
			"Укажите их вручную через --game-version и --loader."
		)

	print(f"[*] Сборка: {pack_name}")
	print(f"[*] Minecraft: {mc_version} | Загрузчик: {loader} | Канал: {channel}")

	mods_dir = instance_dir / "minecraft" / "mods"
	if not mods_dir.is_dir():
		mods_dir = instance_dir / "mods"
	if not mods_dir.is_dir():
		raise FileNotFoundError(f"Папка с модами не найдена: {mods_dir}")

	jar_files = []
	for entry in mods_dir.iterdir():
		if entry.is_file():
			if entry.name.endswith(".jar"):
				jar_files.append(entry)
			elif include_disabled and entry.name.endswith(".jar.disabled"):
				jar_files.append(entry)

	print(f"[*] Проверка {len(jar_files)} jar-файлов...")
	if not jar_files:
		print("В папке mods нет jar-файлов.")
		return output_root

	print("[*] Вычисление SHA-512 хэшей...")
	hash_to_path: Dict[str, Path] = {}
	for jar in jar_files:
		h = compute_sha512(jar)
		hash_to_path[h] = jar

	hashes = list(hash_to_path.keys())

	print("[*] Поиск установленных версий на Modrinth...")
	installed_versions = fetch_installed_versions(hashes)
	print(f"[*] Распознано на Modrinth: {len(installed_versions)} из {len(hashes)} модов")

	installed_project_ids = {v["project_id"] for v in installed_versions.values() if v.get("project_id")}

	print("[*] Проверка доступных обновлений на Modrinth...")
	updates_map = fetch_updates(
		list(installed_versions.keys()),
		loader=loader,
		game_version=mc_version,
		channel=channel
	)

	mods_to_update: List[Dict[str, Any]] = []
	project_ids_set = set()

	for h, cur_ver in installed_versions.items():
		new_ver = updates_map.get(h)
		if not new_ver:
			continue

		if new_ver.get("id") != cur_ver.get("id") and new_ver.get("version_number") != cur_ver.get("version_number"):
			project_id = cur_ver.get("project_id")
			if project_id:
				project_ids_set.add(project_id)
				mods_to_update.append({
					"project_id": project_id,
					"current_version": cur_ver,
					"new_version": new_ver,
					"file_path": hash_to_path[h]
				})

	print(f"[*] Доступно обновлений: {len(mods_to_update)}")
	if not mods_to_update:
		print("\nВсе моды актуальны! Обновлений не найдено.")
		return output_root

	# Получаем метаданные проектов (title, slug)
	print("[*] Загрузка метаданных проектов...")
	projects_data = fetch_projects(list(project_ids_set))

	# Сбор цепочки версий и ченджлогов для каждого обновляемого мода
	print("[*] Получение детальных ченджлогов версий...")
	updated_items = []
	new_version_objs = []

	for item in mods_to_update:
		project_id = item["project_id"]
		cur_ver = item["current_version"]
		new_ver = item["new_version"]
		new_version_objs.append(new_ver)
		proj = projects_data.get(project_id, {})

		project_title = proj.get("title") or cur_ver.get("name") or item["file_path"].stem
		project_slug = proj.get("slug") or project_id

		all_versions = fetch_project_versions(project_id, loader, mc_version)

		cur_date = cur_ver.get("date_published", "")
		new_date = new_ver.get("date_published", "")
		cur_id = cur_ver.get("id")
		new_id = new_ver.get("id")
		cur_ver_num = cur_ver.get("version_number")

		filtered_versions = []
		found_new = False

		for ver in all_versions:
			vid = ver.get("id")
			vdate = ver.get("date_published", "")
			vnum = ver.get("version_number")
			vtype = ver.get("version_type", "release")

			if channel == "release" and vtype != "release":
				continue
			elif channel == "beta" and vtype not in ("release", "beta"):
				continue

			if vid == new_id or vnum == new_ver.get("version_number"):
				found_new = True

			if found_new:
				if vid == cur_id or vnum == cur_ver_num or (cur_date and vdate <= cur_date):
					break
				filtered_versions.append(ver)

		if not filtered_versions:
			for ver in all_versions:
				vid = ver.get("id")
				vdate = ver.get("date_published", "")
				vnum = ver.get("version_number")
				vtype = ver.get("version_type", "release")

				if channel == "release" and vtype != "release":
					continue
				elif channel == "beta" and vtype not in ("release", "beta"):
					continue

				if vid != cur_id and vnum != cur_ver_num:
					if cur_date and vdate > cur_date:
						if not new_date or vdate <= new_date:
							filtered_versions.append(ver)

			if not filtered_versions and new_ver:
				filtered_versions = [new_ver]

		updated_items.append({
			"title": project_title,
			"slug": project_slug,
			"current_version": cur_ver.get("version_number"),
			"new_version": new_ver.get("version_number"),
			"new_version_obj": new_ver,
			"versions": filtered_versions
		})

	updated_items.sort(key=lambda x: x["title"].lower())

	# Проверяем новые зависимости
	print("[*] Анализ зависимостей...")
	new_dependencies = resolve_dependencies(
		new_version_objs,
		installed_project_ids,
		loader=loader,
		game_version=mc_version,
		channel=channel
	)

	dep_project_ids = [d["project_id"] for d in new_dependencies if d.get("project_id")]
	dep_projects_data = fetch_projects(dep_project_ids) if dep_project_ids else {}

	# Создаем целевую подпапку "имя модпака (дата время)"
	timestamp = datetime.now().strftime("%Y-%m-%d %H-%M")
	folder_title = f"{sanitize_folder_name(pack_name)} ({timestamp})"
	target_dir = output_root / folder_title

	if target_dir.exists():
		timestamp_sec = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
		folder_title = f"{sanitize_folder_name(pack_name)} ({timestamp_sec})"
		target_dir = output_root / folder_title

	target_dir.mkdir(parents=True, exist_ok=True)
	print(f"\n[+] Создана папка отчета: {target_dir}")

	# Формирование README.md с изоляцией нужных версий
	readme_parts = []

	for mod in updated_items:
		title = mod["title"]
		old_v = mod["current_version"]
		new_v = mod["new_version"]
		slug = mod["slug"]

		version_url = f"https://modrinth.com/mod/{slug}/version/{new_v}"

		mod_block = [
			f"## {title} ({old_v} -> {new_v})\n",
			f"[ссылка на версию на модристе]({version_url})\n"
		]

		blocks = build_mod_changelog_blocks(mod, mc_version)
		for vnum, changelog_text in blocks:
			mod_block.append(f"### {vnum}\n")
			if changelog_text:
				normalized = normalize_changelog_headings(changelog_text)
				mod_block.append(f"{normalized}\n")
			else:
				mod_block.append("*Описание изменений отсутствует.* \n")

		readme_parts.append("\n".join(mod_block).strip())

	# Добавляем раздел о новых зависимостях, если они обнаружены
	if new_dependencies:
		dep_blocks = ["## Новые необходимые зависимости (Dependencies)\n"]
		for dep_info in new_dependencies:
			d_ver = dep_info["version"]
			d_proj_id = dep_info["project_id"]
			d_req_by = dep_info["required_by"]
			d_proj = dep_projects_data.get(d_proj_id, {})

			d_title = d_proj.get("title") or d_ver.get("name") or d_proj_id
			d_slug = d_proj.get("slug") or d_proj_id
			d_ver_num = d_ver.get("version_number")
			d_url = f"https://modrinth.com/mod/{d_slug}/version/{d_ver_num}"

			primary = get_primary_file(d_ver)
			fname = primary.get("filename") if primary else "файл не найден"

			dep_blocks.append(
				f"### {d_title} ({d_ver_num})\n\n"
				f"[ссылка на версию на модристе]({d_url})\n\n"
				f"- **Файл**: `{fname}`\n"
				f"- **Требуется для**: {d_req_by}\n"
			)
		readme_parts.append("\n".join(dep_blocks).strip())

	readme_content = "\n\n---\n\n".join(readme_parts)
	readme_path = target_dir / "README.md"
	with open(readme_path, "w", encoding="utf-8") as f:
		f.write(readme_content)
	print(f"[+] README.md сохранен в {readme_path}")

	# Автоматическая генерация сжатого дайджеста OVERVIEW.md по закрепленным правилам
	try:
		from generate_overview import generate_overview
		generate_overview(readme_path, target_dir / "OVERVIEW.md")
	except Exception as ex:
		print(f"[!] Внимание: не удалось сформировать OVERVIEW.md: {ex}", file=sys.stderr)

	# Скачивание файлов обновлений и зависимостей
	if not skip_download:
		print("\n[*] Скачивание файлов обновлений...")
		for mod in updated_items:
			ver_obj = mod["new_version_obj"]
			primary_file = get_primary_file(ver_obj)
			if not primary_file:
				print(f"[!] Файл для скачивания не найден для {mod['title']}", file=sys.stderr)
				continue

			fname = primary_file.get("filename")
			furl = primary_file.get("url")
			fsha512 = primary_file.get("hashes", {}).get("sha512")
			size_mb = (primary_file.get("size", 0)) / (1024 * 1024)

			dest_file = target_dir / fname
			print(f"[+] Скачивание: {fname} ({size_mb:.2f} MB)...")
			download_file(furl, dest_file, expected_sha512=fsha512)

		if new_dependencies:
			print("\n[*] Скачивание файлов новых зависимостей...")
			for dep_info in new_dependencies:
				d_ver = dep_info["version"]
				primary_file = get_primary_file(d_ver)
				if not primary_file:
					continue

				fname = primary_file.get("filename")
				furl = primary_file.get("url")
				fsha512 = primary_file.get("hashes", {}).get("sha512")
				size_mb = (primary_file.get("size", 0)) / (1024 * 1024)

				dest_file = target_dir / fname
				print(f"[+] Скачивание зависимости: {fname} ({size_mb:.2f} MB)...")
				download_file(furl, dest_file, expected_sha512=fsha512)

		print(f"\n[+] Все файлы успешно сохранены в: {target_dir}")

	return target_dir


def main():
	parser = argparse.ArgumentParser(
		description="Получение списка обновлений модов с Modrinth с ченджлогами, скачиванием файлов и зависимостей."
	)
	parser.add_argument(
		"-i", "--instance",
		default=r"C:\Users\RislaeD\AppData\Roaming\ElyPrismLauncher\instances\Create- Aeronautics S2",
		help="Путь к папке экземпляра Prism Launcher / PineconeMC"
	)
	parser.add_argument(
		"-o", "--output-dir",
		default=".",
		help="Корневая папка для создания подпапки отчета (по умолчанию текущая)"
	)
	parser.add_argument(
		"-c", "--channel",
		default="release",
		choices=["release", "beta", "alpha", "all"],
		help="Канал обновлений (по умолчанию: release)"
	)
	parser.add_argument(
		"--loader",
		default=None,
		help="Принудительно указать загрузчик (neoforge, forge, fabric, quilt)"
	)
	parser.add_argument(
		"--game-version",
		default=None,
		help="Принудительно указать версию Minecraft (например, 1.21.1)"
	)
	parser.add_argument(
		"--include-disabled",
		action="store_true",
		help="Включать отключенные моды (.jar.disabled)"
	)
	parser.add_argument(
		"--skip-download",
		action="store_true",
		help="Не скачивать файлы jar, только сгенерировать README.md"
	)

	args = parser.parse_args()
	instance_path = Path(args.instance)

	if not instance_path.exists():
		print(f"[!] Путь к экземпляру не найден: {instance_path}", file=sys.stderr)
		sys.exit(1)

	output_root = Path(args.output_dir)
	if not output_root.is_absolute():
		output_root = Path(__file__).resolve().parent / output_root

	try:
		check_and_download_updates(
			instance_dir=instance_path,
			output_root=output_root,
			channel=args.channel,
			custom_loader=args.loader,
			custom_game_version=args.game_version,
			include_disabled=args.include_disabled,
			skip_download=args.skip_download
		)
	except Exception as ex:
		print(f"[!] Ошибка выполнения: {ex}", file=sys.stderr)
		sys.exit(1)


if __name__ == "__main__":
	main()
