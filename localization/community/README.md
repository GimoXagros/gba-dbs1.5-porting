# Contribute a translation · 번역 참여

[Download the English sample / 영어 샘플 받기](https://raw.githubusercontent.com/GimoXagros/gba-dbs1.5-porting/main/localization/community/en.json)

Change the top line from `English` to the name of your language as it should appear in the game. Then translate the English phrases on the right. Keep `{count}` and `{number}` where the game should show a number. You can leave any other phrase in English.

맨 위의 `English`를 게임에 표시할 언어 이름으로 바꾸고, 각 줄의 오른쪽만 번역해 주세요. `{count}`와 `{number}`는 게임에서 숫자가 들어갈 자리에 두면 됩니다. 번역하지 않은 문구는 영어 그대로 두셔도 돼요.

```json
{
  "한국어": {
    "PRESS START": "시작 버튼을 눌러 주세요!",
    "OPTIONS": "설정",
    "BATTLE {number}": "대전 {number}"
  }
}
```

Share your JSON in the Discord playtest thread or [open a GitHub issue](https://github.com/GimoXagros/gba-dbs1.5-porting/issues/new). 완성한 파일은 디스코드 플레이테스트 글이나 GitHub 이슈로 보내 주세요.
