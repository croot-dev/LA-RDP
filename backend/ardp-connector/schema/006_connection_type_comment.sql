-- connection_type 의 주석에 jira 를 더합니다. 004 는 이미 적용되어 고치지 않습니다.
COMMENT ON COLUMN ardp.con_connections.connection_type IS
    'ftp, postgres, jira 중 하나다. 어느 드라이버를 쓸지와 config 에 어떤 키가 필요한지를 이 값이 정한다.';
