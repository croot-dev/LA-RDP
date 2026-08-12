# config/

Spring Boot 의 `application.yml` 과 같은 자리다.

```
backend/ardp-*/src/**/resources/application.yaml   ← 모듈이 소유한 기본값
  └─ config/application.yaml                        ← 전 환경 공통
      └─ config/application-<profile>.yaml          ← 환경 차이는 여기서 끝난다
          └─ 환경변수 ARDP_<GROUP>__<KEY>__<PROP>     ← 컨테이너 · K8s Secret
```

뒤가 앞을 덮는다. **코드에는 어떤 환경 분기도 없다.**

```bash
ARDP_PROFILE=prod ARDP_STORES__VECTOR__BINDING=milvus ardp doctor
```

## 자격증명은 여기 두지 않는다

비밀번호 · API 키는 항상 환경변수(로컬은 `.env`, K8s는 Secret)로만 들어온다.
yaml 에는 «어느 Secret 을 볼지»만 적는다.

## 새 환경을 추가할 때

`application-<이름>.yaml` 한 장이면 끝난다. 코드도 차트도 건드리지 않는다.
