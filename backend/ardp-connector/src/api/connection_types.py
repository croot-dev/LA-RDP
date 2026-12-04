"""커넥션 유형 목록과 유형별 등록 폼 스키마, 스캔 목록 열 정의를 제공한다.

`list_columns` 도 여기서 함께 반환한다. 화면은 스캔 목록을 열기 전에 표 머리글을 그려야 하고,
목록 응답마다 열 정의를 넣으면 같은 데이터를 항목 수만큼 반복해 보내게 되기 때문이다.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.drivers.registry import REGISTRY
from src.schemas import ColumnOut, ConnectionTypeList, ConnectionTypeOut

router = APIRouter(tags=["connection-types"])


@router.get("/connection-types", response_model=ConnectionTypeList, summary="커넥션 유형 목록 조회")
def list_connection_types() -> ConnectionTypeList:
    """등록 가능한 커넥션 유형과 유형별 설정 스키마, 목록 컬럼 정의를 반환합니다.

    화면은 이 응답으로 커넥션 등록 폼을 그리고, 스캔 결과 목록의 컬럼 머리를
    구성합니다. 저장소를 조회하지 않으므로 DB 연결 상태와 무관하게 항상
    응답합니다.

    - `config_schema` 는 JSON Schema 형식이며, 등록 폼의 입력 필드를 정의합니다.
    - `list_columns` 는 해당 유형의 스캔 결과에서 어떤 컬럼을 어떤 이름으로
      보여줄지 정의합니다.
    """
    return ConnectionTypeList(
        types=[
            ConnectionTypeOut(
                connection_type=driver.connection_type,
                label=driver.label,
                config_schema=driver.config_model.model_json_schema(),
                list_columns=[
                    ColumnOut(field=column.field, label=column.label, type=column.type)
                    for column in driver.list_columns()
                ],
            )
            for driver in sorted(REGISTRY.values(), key=lambda d: d.label)
        ]
    )
