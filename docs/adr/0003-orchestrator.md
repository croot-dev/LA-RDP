# orchestrator 정의. `backend\ardp-app-orchestrator`에 해당
- orchestrator는 직접 데이터를 처리하는 주체라기보다, 데이터 처리 작업들을 지휘하는 주체임
- 다음의 역할을 해야함
scheduling	언제 작업을 실행할지 결정(batch처리, event처리)
Dependency Management	선행 작업 완료 후 후속 작업 실행
Execution Coordination	어떤 작업/컨테이너를 실행할지 지시
State Management	요청, 실행 중, 성공, 실패 등의 상태 관리
Retry / Failure Handling	실패 시 재시도 또는 오류 처리
Monitoring	전체 파이프라인 실행 상황 추적
Resource Coordination	워커·컨테이너·컴퓨팅 자원과 실행 연결
- 작업처리 주체는 컴포넌트가 함
- 작업처리 단위는 컴포넌트내 run이 함
- 모든 작업 key는 job_id * component_id * run_id 임  run 구분은 run_type으로 설명 함(1-file, n-file, block, section 등 다양한 타입값 가질 수 있음)
- orchestrator는 job_id * component_id * run_id를 발급하는 주체
- component_id(ardp-app-api, ardp-app-orchestrator, ardp-connector, ardp-core, ardp-extractor, ardp-domain-context-semantic, ardp-domain-context-relation, ardp-governance, ardp-packager)를 가짐
- orchestrator는 (ardp-connector, ardp-core, ardp-extractor, ardp-domain-context-semantic, ardp-domain-context-relation, ardp-governance, ardp-packager)에 작업(run_id)을 api로 요청함
- orchestrator는 (ardp-connector, ardp-core, ardp-extractor, ardp-domain-context-semantic, ardp-domain-context-relation, ardp-governance, ardp-packager)에 작업(run_id) 요청 전 component의 healty 체크를 하고 요청함
- 작업 요청(run_id)을 받은 component는 (ardp-connector, ardp-core, ardp-extractor, ardp-domain-context-semantic, ardp-domain-context-relation, ardp-governance, ardp-packager) 작업이 완료되면 완료됫다는 응답을 orchestrator에 보내야 함
- orchestrator는 사용자가 등록한 job_id에 해당하는 component_id와 run_id를 알고 상태 관리(작업등록, 작업요청, 작업완료)해야함 

- orchestrator는 쿠버환경에서의 job이 실행될 수 있게 Resource Coordination을 해야 함


# 결정
- 본 ARDP 에서 논리적인 개념인 job_id * component_id * run_id에 대한 상태관리, 작업관리를 위한 스키마는 별도(별도개발)로 가짐
- 그러나 아래의 역할을 모두 개발 할 수 없어서 dagster를 도입하여 대응 
scheduling	언제 작업을 실행할지 결정(batch처리, event처리)
Dependency Management	선행 작업 완료 후 후속 작업 실행
Execution Coordination	어떤 작업/컨테이너를 실행할지 지시
State Management	요청, 실행 중, 성공, 실패 등의 상태 관리
Retry / Failure Handling	실패 시 재시도 또는 오류 처리
Monitoring	전체 파이프라인 실행 상황 추적
Resource Coordination	워커·컨테이너·컴퓨팅 자원과 실행 연결
- 단, dagster외 다른 툴 도입시 변경 교체할 수 있어야 함
- 개별 독립된 컴포넌트는 dagster를 모름

