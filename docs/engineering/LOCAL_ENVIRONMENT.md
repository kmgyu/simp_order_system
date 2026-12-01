# Podman 로컬 환경 구성과 MS1.1 검증

적용 범위는 개인 프로젝트의 로컬 개발 환경이다. 검증은 Codex가 실행하고 결과를 기록한다. 사용자 조작이 필요한 경우에는 Podman 설치·머신 시작·권한 승인 등 해당 단계만 안내한다.

## 실행

Podman과 Compose 제공자가 필요하다. 현재 확인한 조합은 Podman 5.7.1과 podman compose가 호출하는 Docker Compose 5.0.0이다. Podman 머신이 실행 중이어야 한다.

저장소 루트에서 다음을 실행한다.

```powershell
podman machine list
# 중지된 머신을 시작할 때
podman machine start podman-machine-default

./scripts/dev-up.ps1
```

dev-up.ps1은 .env가 없으면 .env.example을 복사한다. Compose 구성을 검사하고 이미지를 빌드·기동한 다음 verify-env.ps1을 실행한다. 실패한 명령이 있으면 오류로 종료한다. 어느 작업 디렉터리에서 호출하더라도 스크립트가 저장소 루트를 기준으로 실행된다.

## 환경 변수와 포트

| 항목 | 기본값과 의미 |
| --- | --- |
| MYSQL_PORT | 호스트 접속 포트 3307 |
| DB_HOST / DB_PORT | 백엔드 컨테이너에서 mysql:3306으로 연결. 호스트 포트와 독립 |
| MYSQL_DATABASE / MYSQL_USER / MYSQL_PASSWORD | MySQL 초기화와 백엔드 연결에 같은 값을 전달 |
| BACKEND_PORT | 호스트 API 포트 3000 |
| FRONTEND_PORT | 호스트 화면 포트 8080 |
| VUE_APP_API_BASE_URL | 브라우저에서 접속하는 API 주소. BACKEND_PORT 변경 시 함께 수정 |
| SECRET_KEY | 로컬 Flask 설정. .env.example은 개발용 더미값 |

.env는 Git 추적에서 제외된다. 바뀐 환경 변수는 컨테이너 재생성 후 적용된다. MYSQL_DATABASE·계정·비밀번호 초기화는 새 DB 볼륨에서만 수행된다. 기존 볼륨이 있는 상태에서 변수만 바꾸면 기존 DB의 계정이나 데이터는 자동 전환되지 않는다.

초기화 SQL은 MySQL 이미지가 선택한 MYSQL_DATABASE에서 실행되며 스키마와 시드를 구성한다. 기존 볼륨에서 시드 검증이 실패하면 현재 데이터를 먼저 확인한다. 데이터 초기화가 필요하면 삭제 대상과 영향·복구 방법을 확인하고 별도 승인을 받는다.

## 검증

기동 후 언제든 다음 명령으로 다시 확인할 수 있다.

```powershell
./scripts/verify-env.ps1
```

검증 스크립트는 현재 컨테이너의 설정으로 DB에 접속해 버전·격리수준, 7개 InnoDB 테이블, 초기 카테고리·테이블·메뉴·QR ID를 확인한다. 이어 호스트 포트에서 GET /menu/1과 프런트엔드 HTTP 응답을 검사한다. DB 검증과 API 호출은 조회만 수행한다. 실제 주문 생성과 취소 결함 재현은 MS1.3, 독립 MySQL 테스트 DB는 MS1.2에서 진행한다.

정상 출력은 DB 검증 JSON과 backend/frontend HTTP 통과 메시지다. 실패 시 검증 명령은 오류로 종료한다. 접속 오류에 인증 값이 포함되지 않도록 DB 검증기는 예외 종류만 출력한다.

일반 개발 중 주문 등으로 재고가 바뀔 수 있어 재실행 시 초기 재고 수량까지 고정하지 않는다. 초기 시드는 menu_id=4 재고 10, 5 재고 1, 6 재고 0/판매 불가, 7~9 무제한으로 정의되어 있다.

## 로그와 종료

```powershell
podman compose logs -f backend
podman compose ps
./scripts/dev-down.ps1
```

볼륨 삭제 옵션은 데이터를 제거하므로 명시적으로 초기화할 때만 사용한다.

MS1.1의 실행 결과와 남은 항목은 [마일스톤](../planning/MILESTONES.md)에 기록한다.
