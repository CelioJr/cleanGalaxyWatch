# Galaxy Watch 4 performance and battery diagnostic — 2026-12-21

## Scope

Read-only ADB diagnostics on the owner's SM-R860 after the four previously approved voice-assistant and payment packages were disabled. No additional watch setting or package state was changed. Raw dumps remain in the private macOS Application Support directory and are not part of this repository.

## Observations

| Area | Observed result | Interpretation |
| --- | --- | --- |
| Battery | About 40–42 percentage points discharged in 1 h 19 min; 95.1% of that interval had the screen off. The battery was at 18% near the end of collection. | Drain was unusually fast during this diagnostic interval. It is not a normal-use measurement because Wi-Fi ADB debugging was active. |
| Wireless debugging | Wi-Fi kernel active for 1 h 13 min (92.5% of the interval); a `Multicaster{AdbMulticastLock}` was held, and battery statistics recorded 1 h 11 min of Wi-Fi multicast lock time. | The debugging service is a confirmed source of sustained network activity. Android states that a multicast lock can cause noticeable battery drain. The dumps do not quantify how much of the total drain it caused. |
| Wi-Fi signal | Mostly in the moderate RSSI range, −77.5 to −66.25 dBm. | May increase radio work while Wi-Fi remains active; its separate contribution is not established. |
| CPU and memory | Short samples showed spikes in `system_server`, the Samsung UI, and the Sporty Classic watch face. A later sample was quiet. About 363 MiB of RAM was available; about 367 MiB of swap was in use. | There may be intermittent UI and memory pressure, but these readings were collected during ADB diagnostics and do not prove a persistent app bottleneck. The watch face used about 86 seconds of CPU across the 79-minute battery window. |
| Storage and heat | About 6.2 GB of user storage free; thermal status 0, with no active CPU cooling limit. | Storage exhaustion and thermal throttling were not observed. |
| Battery condition | Android reported battery health as `good`, but did not provide a measured remaining capacity. | Battery wear cannot be ruled in or out from this dump. |

## Assessment

**Highest-confidence avoidable load:** wireless ADB debugging left active during normal use. Its multicast lock and prolonged Wi-Fi activity make the current battery statistics unsuitable for judging whether package changes helped. The four disabled packages were not identifiable as the dominant drain in this interval.

**Possible secondary cause of lag:** short UI/watch-face CPU spikes and some memory pressure. The available samples do not support disabling additional packages. Spotify and Strava were installed, but this interval did not establish either as a major consumer.

## Next checks

1. On the watch, turn off **Wireless debugging** after ADB work. If Wi-Fi is not needed for daily use, use the watch's normal Wi-Fi setting rather than leaving it on solely for debugging. Keep Bluetooth, GPS, heart-rate recording, and Samsung Health available for workouts.
2. Charge the watch, then compare battery percentage over a normal-use interval with wireless debugging off. Record start/end level, duration, screen and workout use, and whether the watch stayed paired to the phone. Do not compare this with the ADB-heavy interval as if conditions matched.
3. If navigation still feels slow without debugging, compare the current Sporty Classic watch face with a simpler built-in face for a day. Do not disable its package based on one CPU spike.
4. If rapid drain continues, run **Samsung Members → Support → Connected device diagnostics → Battery status** on a compatible paired Samsung phone. ADB's `good` health flag is not a capacity test.

No performance profile is validated because the owner skipped the reference workouts and no comparable normal-use battery test has been completed. The private snapshot and journal remain available for `python3 scripts/watchctl.py rollback --all` if an essential feature regresses.

## References

- [Android: Batterystats and Battery Historian](https://developer.android.com/topic/performance/power/setup-battery-historian)
- [Android: Wi-Fi multicast lock and battery impact](https://developer.android.com/reference/android/net/wifi/WifiManager.MulticastLock)
- [Android: memory assessment with `dumpsys meminfo`](https://developer.android.com/topic/performance/memory/guide/tools-overview)
- [Samsung: Galaxy Watch battery troubleshooting](https://www.samsung.com/us/support/troubleshoot/TSG10007314/)
- [Samsung: Galaxy Watch battery diagnostics](https://www.samsung.com/us/support/galaxy-battery/about-battery/)
