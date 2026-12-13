# A12 55秒版の再利用資産

2026-12-13登録の「整体院福佳 明るさ調整版」が現行基準です。

設定はスキル直下の `references/a12-production-profile.json` が正本です。そこで `pathBase: skill_root` としたすべてのファイルパスを、SKILL.mdのあるディレクトリから解決してください。このフォルダの `asset-manifest.json` 内のpathだけはmanifestのあるディレクトリ基準です。

- graphics/: 回収元とbyte一致の本文・院情報帯・口コミTSX。登録時はprofileのrenderer寸法・runtime・propertiesを使い、各配置ではcue/slotのpropsを全て適用します。
- audio/a12-approved-reference-mix.m4a: 完成見本からAACを無変換抽出した55秒ミックス。本文変更なしならこれ1本を使用します。
- audio/a12-narration-01〜08.mp3: 実際に採用されたMorgan・日本語・速度1.1の声。変更や再配置が必要な場合の補助経路です。
- audio/a12-separated-instrumental.wav: 採用済みの分離BGM。元35秒音源をprofileどおり2区間配置しています。完成ミックスと同時に重ねません。
- images/: 脊柱管狭窄症・側弯症の説明図。profileどおり3区間に再利用します。

Noto Serif JP900のfamilyと実設定を回収しています。同梱の同family書体は `assets/a08-fonts/NotoSerifJP-Black.otf` です。元の書き出しで使われたフォントバイナリの版までは不明のため、実レンダーで字形・欠字・幅を確認します。

院名・アクセス・今回の施術素材・実口コミはクライアントに合わせます。初回料金はこの見本では非表示で、掲載の指定があるときだけ今回の確認済み金額と条件で追加します。口コミrendererは星5を描くため星5の実口コミを使用し、評価が違う場合はその評価を正しく描画する変更が必要です。

新しい有料生成は行っていません。音楽の原曲名や第三者利用条件を音源回収だけで同定したものではありません。保存済み設定の回収と、別の素材・別PCでの完成検証は区別します。
