#!/usr/bin/env python3
"""Publish the kit files and pinned Codex instructions into a library Site checkout."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def instructions(version, updater):
    # This is copied as a plain-language request. The website never runs an installer.
    return f"""【動画編集セットの自動更新】
Codexへの依頼です。現在の作業フォルダ直下の配布版.jsonを確認してください。直下になく「動画編集セット」の中にだけある場合は、内側のフォルダを開く手順を案内してください。ZIPのままなら展開方法を案内し、別の場所へ重複導入しないでください。更新先は {version}。旧版の更新案内よりこの依頼を優先し、公式の配布ファイルだけを更新してください。素材・完成動画・個人設定・手修正は保持し、GitHub登録や再導入は不要です。
既に同版で配布ファイル一覧.jsonと必要なファイルが揃っていれば更新不要です。より新しい版も戻しません。旧版または不足時は次の公式更新用ファイルをcurl等で一時保存し、SHA-256が下記と一致した場合だけ、内容を確認の上、対象フォルダで python3 -I "保存したファイルの絶対パス" --root . を実行してください。Python 3はCodex同梱版も使えます。
https://seitai-reel-library.ryo60129109.chatgpt.site/assets/reel-kit/{updater['path']}
SHA-256 {updater['sha256']}
結果のactiveRoot（更新不要なら現在のフォルダ）の .agents/skills/reference-video-edit-library/SKILL.md と、選択済みの場合だけ見本の資料を読み直し、この下の依頼へそのまま進んでください。競合時は元の個人設定を尊重し公式版の場所を伝えてください。素材・保存先は元の案件のままです。失敗時は未更新と伝え、確認できた範囲で進めてください。フォルダ版ではライブラリーの重複導入を省き、必要な編集・音声プラグインだけ名称・用途・本人の操作を案内してください。フォルダ版を使っていなければこの更新は行いません。
初回設定の依頼は接続確認まで。制作時は本人の個別指定を優先し、次に配布フォルダのAGENTS.mdの共通ルールを適用してください。広告で料金を出すなら確認済み初回料金のみ。通常料金・適用条件は省き、標準の予約案内は「ご予約は下のリンクから」。現場の患者さんの顔だけを横顔・反射も含めて追従保護し、掲示写真・先生・スタッフは除外。完成MP4はPCと今回の素材Drive直下の「編集済み」に保存・照合し、保存先不明なら確認します。"""


def sync(package, dist):
    web = package / 'web'
    meta = json.loads((web / 'manifest.json').read_text(encoding='utf-8'))
    version = meta['version']
    info = meta['updater']
    config = json.loads((dist / 'siteconfig.json').read_text(encoding='utf-8'))
    if config['siteUrl'].rstrip('/') != 'https://seitai-reel-library.ryo60129109.chatgpt.site':
        raise ValueError('Wrong site')
    if not re.fullmatch(r'\d+\.\d+\.\d+',version) or info['path'] != f'update-{version}.txt':
        raise ValueError('Unsafe update path or version')
    if sha(web / info['path']) != info['sha256'] or sha(package/'動画編集セット/配布ファイル一覧.json') != info['indexSHA256']:
        raise ValueError('Updater/index mismatch')
    files = {info['path'], 'manifest.json'}
    for i, part in enumerate(meta['parts'], 1):
        if part['path'] != f'reel-editing-kit-{version}.part{i:02d}' or sha(web / part['path']) != part['sha256']:
            raise ValueError('Part mismatch')
        files.add(part['path'])
    prefix = instructions(version,info)
    app = (dist / 'app.js').read_text(encoding='utf-8')
    def sub_once(text, expr, value):
        result, n = re.subn(expr, lambda _:value, text, flags=re.M)
        if n != 1:
            raise ValueError('Missing or ambiguous integration point: '+expr)
        return result
    app = sub_once(app, r'^  const folderUpdate = .*?;$', '  const folderUpdate = '+json.dumps(prefix,ensure_ascii=False)+';')
    app = sub_once(app, r"^  const releaseVersion = '[^']+';$", "  const releaseVersion = '"+version+"';")
    setup = (package/'動画編集セット/requests/初回導入.txt').read_text(encoding='utf-8').strip()
    if 'const initialSetup = ' in app:
        app = sub_once(app, r'^  const initialSetup = .*?;$', '  const initialSetup = '+json.dumps(setup,ensure_ascii=False)+';')
    outputs = {'app.js':app}
    for page,field in [('start.html','chatcut-setup-text'),('guide.html','copy-14')]:
        t = (dist / page).read_text(encoding='utf-8')
        exp = r'(?<=<textarea id="' + field + r'")[^>]*>([\s\S]*?)</textarea>'
        match = re.search(exp,t)
        body = match.group(1).split('\n\n',1)[1] if match.group(1).startswith('【動画編集セットの自動更新】') else match.group(1)
        if field=='chatcut-setup-text': body = setup
        body = re.sub(r'案内版：\d+\.\d+\.\d+', '案内版：'+version, body)
        t = t[:match.start(1)] + html.escape(prefix,quote=False) + '\n\n' + body + t[match.end(1):]
        outputs[page] = t
    outputs['index.html'] = (dist / 'index.html').read_text(encoding='utf-8')
    for name in ('index.html', 'start.html','guide.html'):
        outputs[name] = re.sub(r'((?:start|guide|quickstart)\.(?:js|css)\?v=)\d+\.\d+\.\d+', lambda m:m[1]+version,outputs[name])
        outputs[name] = re.sub(r'共有版 \d+\.\d+\.\d+', '共有版 '+version,outputs[name])
        outputs[name] = re.sub(r'v\d+\.\d+\.\d+ · ZIP', 'v'+version+' · ZIP', outputs[name])
        outputs[name] = re.sub(r'((?:app|download-kit)\.js\?v=)\d+\.\d+\.\d+', lambda m:m[1]+version,outputs[name])
    config['libraryVersion'] = version
    outputs['siteconfig.json'] = json.dumps(config,ensure_ascii=False,indent=2)+'\n'
    target = dist / 'assets/reel-kit'
    for name in files:
        shutil.copyfile(web / name,target / name)
    for stale in target.iterdir():
        if stale.name not in files and re.fullmatch(r'reel-editing-kit-[0-9.]+\.part\d+|update-[0-9.]+\.txt',stale.name):
            stale.unlink()
    for name, text in outputs.items():
        (dist / name).write_text(text,encoding='utf-8')
    print(version, info['sha256'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--package',type=Path,required=True)
    cli.add_argument('--dist',type=Path,required=True)
    args=cli.parse_args()
    sync(args.package,args.dist)
