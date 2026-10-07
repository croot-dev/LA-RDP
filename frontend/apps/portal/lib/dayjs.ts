/**
 * `duration` · `relativeTime` 플러그인과 한국어 locale 을 등록한 dayjs. 날짜를 다룰 때는 이것을 쓴다.
 *
 * `dayjs` 를 직접 import 하면 등록 전일 수 있고 그때 `fromNow()` 는 영어다.
 *
 * @packageDocumentation
 */

import dayjs from "dayjs";
import "dayjs/locale/ko";
import duration from "dayjs/plugin/duration";
import relativeTime from "dayjs/plugin/relativeTime";

dayjs.extend(duration);
dayjs.extend(relativeTime);
dayjs.locale("ko");

export default dayjs;
