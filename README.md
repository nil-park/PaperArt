# PaperArt — Modular Paper Keycap Clicker Generator

순수 Python 표준 라이브러리만으로 A4 1:1 종이 키캡 클리커 전개도를 생성하는 프로젝트입니다. 치수·접합부 기하학과 커스텀 디자인 스킨을 분리해서, 기본 PoC로 조립 검증을 끝낸 뒤 원하는 디자인 모듈을 그대로 끼워 넣을 수 있습니다.

## 디렉터리 구조

- `specs/clicker_1x4.json`: 치수, 유격, 날개, 스프링, 페이지 여백 스펙 (단일 진실 공급원)
- `src/paperart/spec.py`: JSON 스펙 dataclass 로드
- `src/paperart/svg.py`: mm 단위 SVG 기본 요소 빌더
- `src/paperart/geometry.py`: 베이스(모서리 12개 완봉), 바람개비 탭 키캡, 지그재그 스프링 전개도 및 4방향 회전 변환
- `src/paperart/validate.py`: 자기 교차, 탭 겹침, 구멍 유격, 스프링 압축 두께, A4 여백 자동 검증
- `src/paperart/layout.py`: A4 가로 2페이지 배치, 가로·세로 축척 확인 자, 범례, 조립 안내
- `src/paperart/render.py`: 인쇄용 HTML 생성 및 Edge headless PDF/PNG 변환
- `src/paperart/printer.py`, `scripts/print_images.ps1`: `Samsung SL-C510W` 1:1 직인쇄(하드 마진 보정)
- `src/paperart/designs/base.py`: 커스텀 스킨 인터페이스(`DesignSkin`, `BaseSkin`)
- `src/paperart/designs/poc_blank.py`: 그림 없는 기본 선 PoC 스킨
- `tests/test_geometry.py`: 기하학·위상·3D 접기·스킨 계약 자동 테스트
- `build.py`: 생성·검증·직인쇄 CLI 진입점

## 실행 방법

```powershell
# 자동 검증 테스트
python -m unittest discover -s tests -v

# PoC 도안 생성 (SVG + HTML + PDF + 검수 PNG)
python build.py --spec specs/clicker_1x4.json --design poc_blank --pdf --png

# 종이 출력 없이 프린터 좌표·여백 드라이런 검증
python build.py --spec specs/clicker_1x4.json --design poc_blank --print-dry-run

# Samsung SL-C510W로 1:1(300 DPI) 즉시 인쇄
python build.py --spec specs/clicker_1x4.json --design poc_blank --print
```

산출물은 `dist/poc_blank/` 아래에 생성됩니다.

- `page1.svg`, `page2.svg`: 개별 A4 가로 벡터 전개도
- `poc_blank_a4.html`: 인쇄용 2페이지 HTML (`@page 297mm 210mm`)
- `poc_blank_a4.pdf`: 바로 인쇄할 PDF
- `page1.png`, `page2.png`: 150 DPI 미리보기 이미지

## 커스텀 디자인 모듈 끼워 넣기

`src/paperart/designs/base.py`의 `BaseSkin`을 상속한 `.py` 파일을 작성하고 `create_skin()` 함수를 반환하도록 만든 뒤 `--design <경로>`로 실행합니다.

```python
from paperart.designs.base import BaseSkin, BaseTopCtx, PanelCtx, ThemeStyle
from paperart.svg import rect

class MyCustomSkin(BaseSkin):
    name = "my_design_v1"
    title = "커스텀 4구 키캡"

    def style(self) -> ThemeStyle:
        return ThemeStyle(bleed_mm=1.0, show_guides_on_art=False)

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        # 로컬 좌표 (0,0)~(ctx.width, ctx.height) mm; ctx.index는 0..3
        return rect(0, 0, ctx.width, ctx.height, fill="#e52521")

def create_skin() -> MyCustomSkin:
    return MyCustomSkin()
```

```powershell
python build.py --design skins/my_design_v1.py --pdf --png
```

- 모든 옆면 훅(`paint_keycap_wall`, `paint_base_wall`)은 접었을 때 똑바로 서는 로컬 좌표계 `(0,0)~(width, height)`로 호출됩니다. (`y=0`이 윗면 모서리 쪽, `y=height`가 바닥 쪽)
- `<clipPath>`와 구멍 마스킹, 칼선·접는 선 오버레이는 렌더러가 자동으로 처리합니다.
- PNG/JPG/SVG 파일은 `ctx.embed_image("path/to/art.png")`로 자체 포함(data URI)할 수 있습니다.

## 인쇄 주의사항

- 프린터 설정에서 반드시 **실제 크기(100%) / 페이지에 맞추기 해제**로 출력하세요.
- 출력 후 도안의 `50mm` 축척 확인 자를 실제 자로 재서 일치하는지 확인하세요.
- 일반 A4(80g) PoC 조립 시 모서리와 스프링이 약하면 투명 테이프 코팅으로 보강하면 됩니다.
