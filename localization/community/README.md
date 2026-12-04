# Contribute a game language · 게임 번역 참여

[Download the English JSON template](https://raw.githubusercontent.com/GimoXagros/gba-dbs1.5-porting/main/localization/community/en.json) · [See the menus and banners in game](../../docs/screenshots/european-languages-v105.png)

## English

1. Save a copy of `en.json` in UTF-8. Name it for your language, for example `pt-BR.json`. Set `language_code` to your language tag and `language_name` to the name speakers use, for example `Português (Brasil)`.
2. Under `strings`, translate the values on the right. Keep the keys, sections and `format_version` unchanged. For example, `"press_start": "PRESS START"` can become `"press_start": "APERTE START"`. Set `options.language_name` to the short name players should see in the language selector.
3. Keep `{count}` and `{number}` wherever the number belongs in your language. The English win counter literally displays `WIN[S]`. If your language needs different forms for 0, 1 or other counts, include examples in `notes`. Use natural capitalization and accents. The separate character slots and repeated messages belong to different screens or graphics.
4. Send the JSON in the playtest thread or [open a translation issue](https://github.com/GimoXagros/gba-dbs1.5-porting/issues/new). You can paste it in a JSON code block. Partial translations are welcome: leave unfinished values in English and list their keys in `notes`. For a line or image missing from this starter template, include the screen, the English wording and your translation.

The sample covers menus, character nameplates, battle messages, Digimon Shoot, Tamer Tags and link messages from v1.0.5. We'll review submissions, prepare any new glyphs or graphics and check them at the GBA's 240 × 160 resolution before adding a language to a future build.

## 한국어

`en.json`을 UTF-8로 저장하고 언어에 맞게 파일 이름을 바꿔 주세요. 예를 들어 브라질 포르투갈어라면 파일 이름은 `pt-BR.json`, `language_code`는 `pt-BR`, `language_name`은 `Português (Brasil)`입니다.

`strings` 안에서 오른쪽의 영어 문구를 번역해 주세요. 왼쪽 키와 화면 구분은 그대로 두고, `options.language_name`에는 언어 선택창에 표시할 짧은 이름을 적어 주세요. 승수와 스테이지 번호가 들어가는 자리에는 `{count}`와 `{number}`를 남겨 주세요. 숫자에 따라 단어 모양이 달라지면 `notes`에 예시를 적어 주세요.

완성한 파일은 플레이테스트 스레드나 GitHub 이슈로 보내 주세요. 일부만 번역해도 좋습니다. 아직 번역하지 못한 항목은 영어로 두고 키를 `notes`에 적어 주세요. 양식에 없는 문구는 화면 이름, 원문, 번역을 함께 알려 주세요. 제출된 번역은 글꼴과 그래픽을 준비한 뒤 실제 GBA 화면에서 줄 길이와 가독성을 검수합니다.
