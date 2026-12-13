# フォルダ配布版の更新

版番号は plugins/reel-editor/.codex-plugin/plugin.json で上げる。同じ番号で別の配布内容を公開しない。以前の配布一覧を照合するため、released-indices.json と released-markers.json の既存の値は残す。個人用の作業フォルダや案件のファイルは配布元にしない。

1. 新しい版の依頼文・ガイド・テンプレートを更新する。サイト側に見本や依頼文の固有設定がある場合も同期する。通常の編集は requestPrompt()、初回設定は setupPrompt() を通してコピーする。公開用の確認文とハッシュは手で貼らない。
2. リポジトリのルートで `python3 -B scripts/build-portable-kit.py --output-dir ../package` を実行する。専用の出力先を使う。配布ZIPと分割ファイル、配布先の更新プログラムが同じバイト列から生成される。
3. `python3 -B scripts/test_portable_updater.py ../package` を実行する。実際に配った旧ZIPからも一時フォルダで試す。個人の設定や素材・納品済み動画を含め、元の環境を直接テストに使わない。
4. `python3 scripts/prepare-site-update.py --package ../package --dist /path/to/site/dist` の最後のパスに公開用サイトの dist を指定する。公開するプログラムと部品、案内版、依頼文内のSHA-256を一緒に更新する。違う版の部品を混ぜない。全パターンと修正モードでコピー内容を確認する。
5. 今回の next-released-indices.json と next-released-markers.json をそれぞれ scripts/released-indices.json と scripts/released-markers.json へ反映する。これで次版が今回の配布一覧と版情報を照合できる。
6. 既存のサイトへ公開後、未ログインでコピーした依頼文を使い、配布元のプログラムと照合情報が一致することを確認する。過去の配布セットを使って更新し、再実行時に更新対象が残らないこと、公開ZIPがビルドと一致することを確かめる。

起動時は配布版の一覧を既知のダイジェストと照合し、更新対象の内容を個別に検証する。編集済みの配布ファイルと衝突した場合は、同一フォルダ内の .reel-official/版番号 に公式版を用意する。Codexは結果の activeRoot から最新仕様を読み、元の作業フォルダの素材・納品先と個人の編集指定を保持する。照合できない場合には使用者の環境を無条件に書き換えない。
