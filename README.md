# PaperArt

순수 Python 표준 라이브러리만으로 A4 1:1 종이 공예 전개도를 생성하는 도구다. 현재는 1구 키캡 클리커(`clicker`), 6사면체 칼레이도사이클(`kaleidocycle`), 1옥타브 종이 미니 피아노(`piano`), 둥근 26면 고양이(`poly_cat`), 입체 원형 스퀴시(`squishy`)를 지원한다. 치수·접합부 기하학과 디자인 프리셋 데이터를 분리해서, 새 변형(variation)은 Python 코드 없이 JSON 파일이나 번들(`manifest.json` 및 아이콘 파일)로 추가할 수 있다.

## 주요 기능

- 1구 키캡 클리커(`26×26mm` 키캡, 4면 벽면 고정식 상향 Λ 날개 `8.5+8.5mm`, 바닥에서 `8mm` 높이의 접힘선과 바닥까지 닿는 `8mm` 풀칠 면, 테이프 복원, `52×52×20mm` 1조각 하우징, 바닥 구멍 `30×30mm`, A4 1장)를 지원하고, 날개 기구학·뚜껑 회전 간섭·탭 겹침·벽면 바늘 표시 위치를 자동으로 검증한다.
- 6사면체 칼레이도사이클(변 `42mm`, 열 너비 `44.1mm`, 비율 `1.05`, 대각선 산접기 8개·세로 양방향 경첩 6개·분리형 튜브 탭 6개·끝 연결 탭 2개, A4 1장, 권장 100~150g/m²)을 지원하고, 전 회전각 중앙 간섭·이음매 역투영(`w/d` 보정)·접힌 탭 포함·자기 교차를 자동으로 검증한다. `--preview` 옵션으로 외부 CDN 없이 돌려 볼 수 있는 대화형 3D 미리보기 HTML을 함께 만든다.
- 1옥타브 종이 미니 피아노(`22mm` 피치, 흰 건반 7개·검은 건반 5개·용골 리브 3개·트레이·앞쪽 레일·상단 헤더·단일 지그재그 스프링, A4 3장)의 힌지 유격과 회전 간섭을 자동으로 검증하고 조판한다.
- 둥근 26면 고양이(`82.8×64.7×60.2mm` 가로 타원·얼굴 들림·이마→턱 테이퍼, 연결 다리 2+2개가 달린 좌우 뚜껑 2조각, 양옆 탭 없는 겉 몸통 띠 1개, 닫힌 4면체 귀 2개, 몸통 볼 옆면 앞발 그림, 곡선 말림 꼬리 1개, A4 1장, 권장 80~120g/m²)를 지원하고, 평면성·볼록성·3D와 2D 변 길이 일치·자기 교차·절단선과 접힘선 무겹침·접힌 탭 내부 포함·앞발 그림 여백을 자동으로 검증한다. `--preview` 옵션으로 외부 CDN 없는 대화형 3D 미리보기 HTML을 함께 만든다.
- 입체 원형 스퀴시(기본 돔형 `specs/squishy/dome.json`: 지름 `71mm`·평면부 `50mm`·반쪽 높이 `18mm`·8조각 돔 2개·뚜껑 2개·테이프 봉합, 원기둥·도넛형 `specs/squishy/cylinder.json`: 지름 `100mm`·두께 `25mm`·2분할 옆면 띠·선택 구멍 `Ø28mm`·테이프 봉합, 한 덩어리 클램셸 `specs/squishy/clamshell.json`: 8각 `Ø100mm`·두께 `25mm`·연결 옆면 1개·날개 `17.5mm`·겹침 `10mm`·곡선 확장 `+2mm`, A4 1장, 권장 100g/m²)를 지원하고, 외곽 둘레와 원주 일치·인접 이음매 길이 일치·자기 교차·부품 무겹침·A4 여백을 자동으로 검증한다.
- 자기 교차, 탭 겹침, 구멍 유격, 부품 무겹침, A4 여백을 자동으로 검증한다.
- Edge headless 기반 PDF·PNG 변환과 `Samsung SL-C510W` 1:1 직인쇄(A4 세로 고정, 소프트웨어 90° 회전, 하드 마진 보정)를 지원한다.

## 실행 방법

```powershell
# 1구 키캡 클리커 목록 및 도안 생성 (A4 가로 1장, dist/clicker/<대상>)
python build.py clicker --list
python build.py clicker poc_blank --pdf --png
python build.py clicker example_classic --pdf --png
python build.py clicker <bundle>/<variant> --print
python build.py clicker <bundle>/<variant> --print-dry-run

# 사용자 지정 스펙 JSON으로 생성
python build.py clicker --spec path/to/spec.json example_classic --pdf --png

# 6사면체 칼레이도사이클 목록 및 도안 생성 (A4 가로 1장, dist/kaleidocycle/<대상>)
python build.py kaleidocycle --list
python build.py kaleidocycle poc_blank --pdf --png
python build.py kaleidocycle example_classic --pdf --png --preview
python build.py kaleidocycle <bundle>/<variant> --print-dry-run

# 1옥타브 종이 미니 피아노 목록 및 도안 생성 (A4 가로 3장, dist/piano/<대상>)
python build.py piano --list
python build.py piano poc_blank --pdf --png
python build.py piano example_classic --pdf --png
python build.py piano example_classic --print-dry-run

# 둥근 26면 고양이 목록 및 도안 생성 (A4 가로 1장, dist/poly_cat/<대상>)
python build.py poly_cat --list
python build.py poly_cat poc_blank --pdf --png
python build.py poly_cat example_classic --pdf --png --preview
python build.py poly_cat example_classic --print-dry-run

# 입체 원형 스퀴시 목록 및 도안 생성 (A4 가로 1장, dist/squishy/<대상>)
python build.py squishy --list
python build.py squishy poc_blank --pdf --png
python build.py squishy example_classic --pdf --png
python build.py squishy --spec specs/squishy/cylinder.json poc_blank --pdf --png
python build.py squishy --spec specs/squishy/cylinder.json example_donut --pdf --png
python build.py squishy --spec specs/squishy/clamshell.json poc_blank --pdf --png
python build.py squishy example_classic --print-dry-run
```

개발 환경(`uv`, Node.js/`npx`, Git Bash `make` 필요)에서는 Git Bash에서 포매팅과 검사를 실행한다.

```bash
make format   # Prettier + ruff check --fix + ruff format + pyright + pytest + anti-claudeism
make test     # 수정 없이 ruff check + ruff format --check + pyright + pytest
```

## 색상 manifest와 아이콘 번들 추가 방법

변형마다 Python 코드를 쓰지 않고 `presets/local/clicker/<bundle>/`(Git 제외) 또는 `presets/clicker/<bundle>/`(공개 가능) 아래에 `manifest.json`과 아이콘 파일을 배치한다.

```json
{
  "bundle": "mybundle",
  "defaults": {
    "style": { "show_guides_on_art": false, "bleed_mm": 1.0 }
  },
  "variants": {
    "sample": {
      "title": "Sample 1-Key Clicker",
      "keycap": {
        "top": {
          "type": "icon",
          "bg_color": "#ffffff",
          "path": "icons/badge.svg",
          "tokens": { "color": "#337ab7" }
        },
        "wall": { "type": "solid", "color": "#4f8ec4" },
        "pleat_lower": { "type": "solid", "color": "#dceaf5" }
      },
      "housing": {
        "top": { "type": "solid", "color": "#4f6d7a" },
        "wall": { "type": "solid", "color": "#607d8b" },
        "bottom": { "type": "solid", "color": "#4f6d7a" }
      }
    }
  }
}
```

- 지원 `type`: `solid`, `shaded`, `brick`, `circle_letter`, `icon`, `image`
- 아이콘 파일은 `.svg`(`{{token}}` 색상 치환 지원) 외에도 PNG, JPG, GIF처럼 `mimetypes`와 Edge가 지원하는 래스터 형식을 쓸 수 있다.
- 주의: `presets/local/`은 Git에 추적되지 않으므로 `git clean -fdx`를 실행하면 삭제된다. 별도로 백업한다.
- 기존 `presets/clicker/example_classic.json`처럼 단일 `.json` 프리셋도 계속 지원한다.
- 칼레이도사이클, 피아노, 둥근 26면 고양이, 입체 원형 스퀴시 프리셋 및 로컬 번들은 각각 `presets/kaleidocycle/`·`presets/local/kaleidocycle/`, `presets/piano/`·`presets/local/piano/`, `presets/poly_cat/`·`presets/local/poly_cat/`, `presets/squishy/`·`presets/local/squishy/` 아래에 같은 형식으로 배치한다.
  - 단, 칼레이도사이클은 `bands` 배열(정확히 4개 항목)을 쓰고, 항목마다 `label`, `bg_color`, `path`(`.svg`는 `tokens` 치환 지원), `scale`, `offset_x_mm`, `offset_y_mm`, `rotate_deg`, `fit`(`cover`·`contain`·`stretch`)을 지정한다.
  - 입체 원형 스퀴시는 돔형 공용 `shell`·`cap`(`shell_top`·`shell_bottom`·`cap_top`·`cap_bottom`)과 원기둥·도넛형 `top`·`bottom`·`side`·`side_inner`·`hole_diameter_mm`·선택 `extras`(원기둥 모드 전용, 2분할 기준 오른쪽 아래 배치, 절단선은 별도 포함 필요)를 지원하며, `solid`·`radial`·`shaded`·`image`·`icon` 채우기와 뚜껑 테두리(`rim`)를 쓸 수 있다.
  - 원기둥·도넛형은 A4 기본 블리드(`1.5mm`) 기준 지름 약 `103.7mm`까지 배치되고, 지름 `100mm`일 때 구멍은 약 `35mm`까지 들어간다. 2분할 옆면 띠에 `image`·`icon`을 넣으면 `contain` 기본값 기준 그림 중앙이 두 띠의 이음매 위치에 걸쳐 반씩 나뉜다.
  - 클램셸 모드에서 `cap.rim` 폭은 외접원 반지름(`R`) 기준으로 계산한 뒤 다각형으로 자르므로, 변 가운데에서는 `R - 변까지 거리`(기본 `Ø100mm` 8각 기준 약 `3.8mm`) 이하로 지정하면 테두리가 사라진다.
  - 프리셋에 `hole_diameter_mm: 0`을 명시하면 선택 구멍 가이드와 안쪽 띠가 생략된다.

## 인쇄 주의사항

- `build.py clicker --print`는 드라이버 회전 버그를 피하려고 A4 세로 고정, 소프트웨어 90° 회전, 하드 마진 보정으로 1:1 출력한다.
- 출력 후 도안의 **가로·세로 `50mm` 축척 확인 자**를 실제 자로 재서 일치하는지 확인한다.
