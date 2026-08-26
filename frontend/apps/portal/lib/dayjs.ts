/**
 * `utc` 플러그인을 등록한 dayjs. 날짜를 다룰 때는 이것을 쓴다.
 *
 * `dayjs.extend()` 는 전역 부수효과다. `dayjs` 를 직접 import 하면 등록 전일 수 있고
 * 그때 `dayjs.utc` 는 `undefined` 다.
 *
 * @packageDocumentation
 */

import dayjs from "dayjs";
import utc from "dayjs/plugin/utc";

dayjs.extend(utc);

export default dayjs;
