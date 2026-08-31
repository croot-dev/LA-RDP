"""유형 목록 + 폼 스키마 + 목록 컬럼.

**`list_columns` 가 여기 «같이» 있는 이유** — 화면은 커넥션의 유형을 이미 알고
있고, 스캔 목록을 열기 «전»에 표의 머리를 그려야 한다. 목록 응답마다 컬럼을
실어 보내면 같은 것이 237번 왕복한다.
"""

from __future__ import annotations

from fastapi import APIRouter

from connector.drivers.registry import REGISTRY
from connector.schemas import ColumnOut, ConnectionTypeList, ConnectionTypeOut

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
