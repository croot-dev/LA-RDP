"""ardp-packager. 팩 봉인(bundling)과 목적지 발행(publishing)을 맡는 서비스다.

형제 컴포넌트를 import 하지 않는다. 다른 컴포넌트와는 HTTP 로 통신하고, 예외로 오케스트레이터
테이블을 읽기 전용으로 조회한다 (contracts/component-surface.md §6).
검사: tests/architecture/test_06_module_independence.py
"""
