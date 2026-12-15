"""A13. Compile an edited cue sheet to timed, layered libass captions. Standard library only."""
import argparse
import json
import math
import unicodedata
from pathlib import Path

REF = Path(__file__).resolve().parents[1] / 'references'
K = 1080 / 294
STYLES = {
    'narration_mincho_vertical': '明朝白', 'narration_mincho_horizontal': '明朝白',
    'narration_mincho_red_vertical': '明朝赤', 'narration_mincho_gold_vertical': '金茶',
    'narration_mincho_gold_horizontal': '淡金', 'practitioner_gold': '黄金',
    'practitioner_mincho_black_gold': '黒金', 'practitioner_mincho_blue': '青縁',
    'practitioner_white_blue': '青縁', 'patient_white_black': '白黒縁',
    'patient_mincho_gold': '金茶', 'patient_black_gold': '黒金',
    'chapter_black_white': '筆文字', 'narration_red_black': '赤黒縁',
}
HEADER = """[Script Info]
Title: A13
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: 1080
PlayResY: 1920
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: A13,Gen Jyuu Gothic,80,&H00FFFFFF,&H00FFFFFF,&H00110A10,&H80000000,0,0,0,0,100,100,0,0,1,4,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def stamp(t):
    h, t = divmod(round(t * 100), 360000)
    m, t = divmod(t, 6000)
    return f'{h}:{m:02}:{t // 100:02}.{t % 100:02}'


def col(s):
    return '&H' + s[5:7] + s[3:5] + s[1:3] + '&'


def generate(cues):
    palettes = json.loads((REF/'a13-style.json').read_text(encoding='utf-8'))['styles']
    palettes['黒金'] = dict(palettes['黄金'], fill='#120907', stroke='#FBE393', strokePx=2.6)
    events = [HEADER]
    seen = set()
    if not cues:
        raise ValueError('No caption cues')
    for c in cues:
        name, style = c['id'], c['style']
        begin, end = c['start'], c['end']
        if name in seen or not name.isascii() or not name.isalnum() or style not in STYLES:
            raise ValueError('Check id / style: ' + name)
        seen.add(name)
        if not (0 <= begin < end < 36000) or end-begin < 0.04:
            raise ValueError('Invalid cue time: '+name)
        lines = unicodedata.normalize('NFC', c['text']).splitlines()
        if not 1 <= len(lines) <= 2 or any(not line.strip() or any(ch in line for ch in '\\{}') for line in lines):
            raise ValueError('Check line breaks and characters: '+name)
        vertical = c['direction'] == 'vertical'
        if vertical and len(lines) > 1:
            raise ValueError('Use separate cues for vertical columns: '+name)
        x, y = c['centerPx']
        x, y = x*K, 960+(y-287)*K
        w, h = c['boxPx']
        full = max(len(line) for line in lines)
        px = c.get('pitchPx', min(w, h/full) if vertical else min(w/full, h/len(lines)))
        pitch = min(px*K, (1780 if vertical else 995)/full)
        if not math.isfinite(pitch) or pitch < 41:
            raise ValueError('Split long text at a phrase boundary: '+name)
        serif = 'mincho' in style or style == 'chapter_black_white'
        font = 'A07 Reference Serif' if serif else 'Gen Jyuu Gothic'
        font = 'Noto Serif CJK JP' if style == 'chapter_black_white' else font
        p = palettes[STYLES[style]]
        halfW = (pitch if vertical else full*pitch)/2 + 24
        halfH = (full*pitch if vertical else pitch*len(lines)*1.08)/2 + 26
        x, y = max(halfW,min(1080-halfW,x)),max(halfH,min(1920-halfH,y))
        outline = min(p['strokePx']*K,pitch*.118)
        tags = rf'\an5\fn{font}\fs{pitch*1.13:.2f}\fscx100\fscy100\shad0'
        fx = c.get('effect','')
        reveal = '文字送' in fx or '一文字' in fx
        glitch = 'RGB' in fx or '色ずれ' in fx or '虹色' in fx
        gold = 'gold' in style
        for row, line in enumerate(lines):
            groups = list(line) if vertical or reveal else [line]
            for i, letter in enumerate(groups):
                pos = i - (len(groups)-1)/2
                xx = x if vertical else x+pos*pitch
                yy = y + (pos*pitch if vertical else (row-(len(lines)-1)/2)*pitch*1.08)
                if vertical:
                    letter = letter.translate(str.maketrans('ー（）…','丨︵︶︙'))
                t = begin + (min(.085, (end-begin)*.46/len(groups))*i if reveal else 0)
                fade_in = min(int((end-t)*350), 105 if reveal or gold or 'フェード' in fx else 0)
                fade_out = min(int((end-t)*200), 135 if '暗転' in fx or '透過' in fx else 0)
                def add(layer, decoration, until=end):
                    events.append(f'Dialogue: {layer},{stamp(t)},{stamp(until)},A13,{name},0,0,0,,'
                                  + '{'+tags+decoration+'}'+letter+'\n')
                if glitch:
                    for offset, tone in [(-18,'#E31832'),(17,'#09D8F5')]:
                        add(0,rf'\move({xx+offset:.0f},{yy:.0f},{xx:.0f},{yy:.0f},0,100)\bord3\blur2\1c{col(tone)}\3c{col(tone)}\alpha&H48&',min(t+.125,end))
                if gold or reveal:
                    add(1,rf'\pos({xx:.1f},{yy:.1f})\1c&HBBF4FF&\3c&H56C5FF&\blur18\bord12\fad(0,160)',min(t+.23,end))
                common = rf'\fad({fade_in},{fade_out})'
                add(2,common+rf'\pos({xx:.1f},{yy+p["dyPx"]*K:.1f})\bord{outline*1.55:.1f}\blur{p["blurPx"]*K:.1f}\1c{col(p["shadow"])}\3c{col(p["shadow"])}\alpha&H36&')
                anim = rf'\pos({xx:.1f},{yy:.1f})'
                if 'ブレ' in fx:
                    anim += r'\blur9\t(0,110,\blur0.7)'
                add(3,common+anim+rf'\bord{outline:.1f}\1c{col(p["fill"])}\3c{col(p["stroke"])}')
    return ''.join(events)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cues',type=Path,help='Copy a13-cues.json and edit text, start/end in seconds and position.')
    cli.add_argument('out',type=Path,help='New .ass file')
    args = cli.parse_args()
    result = generate(json.loads(args.cues.read_text(encoding='utf-8')))
    if args.out.suffix.lower() != '.ass':
        cli.error('Expected .ass')
    with args.out.open('x',encoding='utf-8') as stream:
        stream.write(result)


if __name__ == '__main__':
    main()
