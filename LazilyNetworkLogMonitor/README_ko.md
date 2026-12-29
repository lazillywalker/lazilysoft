# Lazily Network Log Monitor 0.1.2 시험판

Linux Mint 또는 Ubuntu amd64에서 sudo apt install ./lazily-network-log-monitor_0.1.2-1_amd64.deb 명령으로 설치합니다. 일반 사용자로 실행하여 설정을 확인하고 기록 시작 후 검색하세요. 창을 닫아도 기록은 계속됩니다. 기본값은 7일, 500 MB이며 자동 삭제를 끄면 한도에서 일시 중지합니다.

본인의 연결 정보는 ~/.local/share/lazily-network-log-monitor 에 저장됩니다. 짧은 연결과 비연결 UDP가 누락될 수 있습니다. 자동 전송은 없습니다. 공유 전에 가명 처리된 보고서를 확인하세요. 내보낸 파일은 별도로 관리됩니다. lazily-network-log-remove 실행 시 KEEP은 데이터를 보존합니다.

0.1.2의 오류 기록은 기본적으로 꺼져 있습니다. 시작하면 향후 본인의 저널 오류를 수집하고 로그인 시 자동 시작합니다. 중지하면 해제됩니다. 보관 기간은 기본 30일이며 동일 프로세스 전후 30초를 포함할 수 있습니다. 검색으로 갱신합니다. 기본 JSON에는 본문이 없습니다. 공유 전에 민감한 정보를 확인하세요.

업데이트 전 기존 서비스와 창을 닫고 암호화된 저장소에 백업하세요. 키링과 key.id를 보관하세요. 시각과 건수는 노출됩니다. 감사 기록은 앱 내부 작업만 포함합니다. lazily-network-log-decrypt file.json.lnl file.json 명령으로 내보낸 파일을 복호화하면 평문이 생성됩니다.
