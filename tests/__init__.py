"""아키텍처·계약 검사 묶음.

패키지로 두는 이유: test_03 이 test_01 의 헬퍼를 재사용한다. 패키지가 아니면
`from tests.architecture...` 가 collection 단계에서 ModuleNotFoundError 로 깨지고,
그러면 «구조 검사» 잡이 통째로 돌지 않는다.
"""
