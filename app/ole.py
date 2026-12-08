"""엑셀에 파일(PDF, DWG 등)을 'OLE 개체(패키지)'로 넣기 위한 도구.

- write_cfb   : 복합 문서(Compound File Binary) 작성
- package_bin : Windows 패키지 개체(oleObject.bin) 만들기 - 엑셀에서 더블클릭하면 원래 파일이 열린다
- embed_into_xlsx : openpyxl 로 저장한 xlsx 에 개체를 추가 (oleObjects + VML 아이콘)
"""
from __future__ import annotations

import io
import re
import struct
import zipfile
from xml.sax.saxutils import escape

SECTOR = 512
MINI = 64
CUTOFF = 4096
FREE, ENDCHAIN, FATSECT, DIFSECT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC
NOSTREAM = 0xFFFFFFFF
# {0003000C-0000-0000-C000-000000000046} (Package) 의 바이트 순서
CLSID_PACKAGE = bytes.fromhex("0c00030000000000c000000000000046")


def _sort_key(name: str):
    return (len(name), name.upper())


def write_cfb(streams: dict[str, bytes], root_clsid: bytes = b"\0" * 16) -> bytes:
    names = sorted(streams, key=_sort_key)
    # 1) 작은 스트림 → 미니 스트림
    mini_data = bytearray()
    mini_fat: list[int] = []
    info = {}   # name -> (start, size, is_mini)
    for n in names:
        d = streams[n]
        if len(d) < CUTOFF:
            start = len(mini_fat) if d else ENDCHAIN
            cnt = (len(d) + MINI - 1) // MINI
            for i in range(cnt):
                mini_fat.append(len(mini_fat) + 1 if i < cnt - 1 else ENDCHAIN)
            mini_data += d + b"\0" * (cnt * MINI - len(d))
            info[n] = (start, len(d), True)
    big = [n for n in names if len(streams[n]) >= CUTOFF]

    # 2) 일반 섹터 배치
    sectors: list[bytes] = []
    fat: list[int] = []

    def alloc(data: bytes) -> int:
        if not data:
            return ENDCHAIN
        cnt = (len(data) + SECTOR - 1) // SECTOR
        start = len(sectors)
        for i in range(cnt):
            sectors.append(data[i * SECTOR:(i + 1) * SECTOR].ljust(SECTOR, b"\0"))
            fat.append(start + i + 1 if i < cnt - 1 else ENDCHAIN)
        return start

    for n in big:
        info[n] = (alloc(streams[n]), len(streams[n]), False)
    root_start = alloc(bytes(mini_data)) if mini_data else ENDCHAIN
    mf_bytes = b"".join(struct.pack("<I", x) for x in mini_fat)
    if mf_bytes:
        mf_bytes += struct.pack("<I", FREE) * ((-len(mf_bytes) // 4) % (SECTOR // 4))
    mini_fat_start = alloc(mf_bytes) if mf_bytes else ENDCHAIN
    n_mf = len(mf_bytes) // SECTOR

    # 3) 디렉터리 (루트 + 스트림, 레드-블랙 트리: 가운데를 뿌리로 하는 균형 트리, 모두 검정)
    entries = [("Root Entry", 5, root_start, len(mini_data), root_clsid)] + \
        [(n, 2, info[n][0], info[n][1], b"\0" * 16) for n in names]
    left = [NOSTREAM] * len(entries)
    right = [NOSTREAM] * len(entries)

    def build(lo, hi):   # names[lo:hi] → 디렉터리 번호 (1부터)
        if lo >= hi:
            return NOSTREAM
        mid = (lo + hi) // 2
        left[mid + 1] = build(lo, mid)
        right[mid + 1] = build(mid + 1, hi)
        return mid + 1
    child_root = build(0, len(names))
    dir_bytes = bytearray()
    for i, (name, typ, start, size, clsid) in enumerate(entries):
        nm = name.encode("utf-16-le") + b"\0\0"
        e = nm.ljust(64, b"\0")
        e += struct.pack("<HBB", len(nm), typ, 1)   # 1 = black
        e += struct.pack("<III", left[i], right[i], child_root if i == 0 else NOSTREAM)
        e += clsid + struct.pack("<I", 0) + b"\0" * 16
        e += struct.pack("<IQ", start if start != ENDCHAIN else (ENDCHAIN if typ == 5 else 0), size)
        dir_bytes += e
    dir_bytes += (b"\0" * 64 + struct.pack("<HBB", 0, 0, 0) + struct.pack("<III", NOSTREAM, NOSTREAM, NOSTREAM)
                  + b"\0" * 36 + struct.pack("<IQ", 0, 0)) * ((-len(entries)) % 4)
    dir_start = alloc(bytes(dir_bytes))

    # 4) FAT (+ DIFAT)
    n_fat = n_dif = 0
    while True:
        total = len(sectors) + n_fat + n_dif
        need_fat = (total + SECTOR // 4 - 1) // (SECTOR // 4)
        need_dif = 0 if need_fat <= 109 else (need_fat - 109 + 126) // 127
        if need_fat == n_fat and need_dif == n_dif:
            break
        n_fat, n_dif = need_fat, need_dif
    fat_start = len(sectors)
    fat_ids = list(range(fat_start, fat_start + n_fat))
    dif_ids = list(range(fat_start + n_fat, fat_start + n_fat + n_dif))
    fat += [FATSECT] * n_fat + [DIFSECT] * n_dif
    fat += [FREE] * (n_fat * (SECTOR // 4) - len(fat))
    fat_bytes = b"".join(struct.pack("<I", x) for x in fat)
    for i in range(n_fat):
        sectors.append(fat_bytes[i * SECTOR:(i + 1) * SECTOR])
    rest = fat_ids[109:]
    for k in range(n_dif):
        chunk = rest[k * 127:(k + 1) * 127]
        chunk += [FREE] * (127 - len(chunk))
        nxt = dif_ids[k + 1] if k + 1 < n_dif else ENDCHAIN
        sectors.append(b"".join(struct.pack("<I", x) for x in chunk + [nxt]))

    head = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1" + b"\0" * 16
    head += struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
    head += struct.pack("<IIIIIIIII", 0, n_fat, dir_start, 0, CUTOFF,
                        mini_fat_start if n_mf else ENDCHAIN, n_mf, dif_ids[0] if n_dif else ENDCHAIN, n_dif)
    difat = fat_ids[:109] + [FREE] * (109 - min(109, len(fat_ids)))
    head += b"".join(struct.pack("<I", x) for x in difat)
    assert len(head) == SECTOR
    return head + b"".join(sectors)


def _ansi(s: str) -> bytes:
    try:
        return s.encode("cp949")
    except UnicodeEncodeError:
        return s.encode("cp949", "replace")


def package_bin(filename: str, data: bytes) -> bytes:
    """Windows 'Package' 개체 (\\x01Ole10Native 에 원본 파일 그대로)"""
    path = "C:\\WorkManager\\" + filename
    body = struct.pack("<H", 2)
    body += _ansi(filename) + b"\0" + _ansi(path) + b"\0"
    body += struct.pack("<I", 0x00030000)
    tp = _ansi(path) + b"\0"
    body += struct.pack("<I", len(tp)) + tp
    body += struct.pack("<I", len(data)) + data
    for u in (path, filename, path):   # 유니코드 이름 (한글 파일명)
        body += struct.pack("<I", len(u)) + u.encode("utf-16-le")
    native = struct.pack("<I", len(body)) + body

    def lp(s: str) -> bytes:
        b = s.encode("ascii") + b"\0"
        return struct.pack("<I", len(b)) + b

    def lpu(s: str) -> bytes:
        b = (s + "\0").encode("utf-16-le")
        return struct.pack("<I", len(s) + 1) + b
    comp = struct.pack("<II", 0xFFFE0001, 0x00000A03) + struct.pack("<I", 0xFFFFFFFF) + CLSID_PACKAGE
    comp += lp("OLE Package") + struct.pack("<I", 0) + lp("Package")
    comp += struct.pack("<I", 0x71B239F4) + lpu("OLE Package") + struct.pack("<I", 0) + lpu("Package")
    return write_cfb({"\x01Ole10Native": native, "\x01CompObj": comp,
                      "\x03ObjInfo": b"\x00\x00\x03\x00\x0D\x00"}, CLSID_PACKAGE)


# ------------------------------------------------------------------ xlsx 에 넣기
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_OLE = NS_R + "/oleObject"
REL_IMG = NS_R + "/image"
REL_VML = NS_R + "/vmlDrawing"
EMU_PX = 9525


def embed_into_xlsx(path, objects: list[dict], sheet: str = "xl/worksheets/sheet1.xml"):
    """objects: dict(col, row, x, y, w, h, filename, data, icon_png)  (col/row 0부터, x/y = 칸 안 위치 px)"""
    if not objects:
        return
    zin = zipfile.ZipFile(path)
    files = {n: zin.read(n) for n in zin.namelist()}
    zin.close()
    rels_name = sheet.replace("worksheets/", "worksheets/_rels/") + ".rels"
    rels = files.get(rels_name, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                b'</Relationships>').decode("utf-8")
    used = set(int(x) for x in re.findall(r'Id="rId(\d+)"', rels))
    nid = [max(used, default=0)]

    def new_rel(typ, target):
        nonlocal rels
        nid[0] += 1
        rid = f"rId{nid[0]}"
        rels = rels.replace("</Relationships>", f'<Relationship Id="{rid}" Type="{typ}" Target="{target}"/>'
                                                f'</Relationships>')
        return rid

    vml_no = 1
    while f"xl/drawings/vmlDrawing{vml_no}.vml" in files:
        vml_no += 1
    vml_rid = new_rel(REL_VML, f"../drawings/vmlDrawing{vml_no}.vml")
    vml_rels, ole_xml, shapes = [], [], []
    for i, o in enumerate(objects, start=1):
        shape_id = 1024 + i
        bin_name = f"oleObject_wm{i}.bin"
        img_name = f"oleIcon_wm{i}.png"
        files[f"xl/embeddings/{bin_name}"] = package_bin(o["filename"], o["data"])
        files[f"xl/media/{img_name}"] = o["icon_png"]
        rid_ole = new_rel(REL_OLE, f"../embeddings/{bin_name}")
        rid_img = new_rel(REL_IMG, f"../media/{img_name}")
        vml_rels.append(f'<Relationship Id="rId{i}" Type="{REL_IMG}" Target="../media/{img_name}"/>')
        c, r, x, y, w, h = o["col"], o["row"], o["x"], o["y"], o["w"], o["h"]
        frm = (f"<xdr:col>{c}</xdr:col><xdr:colOff>{x * EMU_PX}</xdr:colOff>"
               f"<xdr:row>{r}</xdr:row><xdr:rowOff>{y * EMU_PX}</xdr:rowOff>")
        to = (f"<xdr:col>{c}</xdr:col><xdr:colOff>{(x + w) * EMU_PX}</xdr:colOff>"
              f"<xdr:row>{r}</xdr:row><xdr:rowOff>{(y + h) * EMU_PX}</xdr:rowOff>")
        ole_xml.append(
            '<mc:AlternateContent><mc:Choice Requires="x14">'
            f'<oleObject progId="Package" dvAspect="DVASPECT_ICON" shapeId="{shape_id}" r:id="{rid_ole}">'
            f'<objectPr defaultSize="0" autoPict="0" r:id="{rid_img}">'
            f'<anchor moveWithCells="1"><from>{frm}</from><to>{to}</to></anchor>'
            '</objectPr></oleObject></mc:Choice>'
            f'<mc:Fallback><oleObject progId="Package" dvAspect="DVASPECT_ICON" shapeId="{shape_id}" '
            f'r:id="{rid_ole}"/></mc:Fallback></mc:AlternateContent>')
        shapes.append(
            f'<v:shape id="_x0000_s{shape_id}" type="#_x0000_t75" style="position:absolute;'
            f'margin-left:0;margin-top:0;width:{w * 0.75:.1f}pt;height:{h * 0.75:.1f}pt;z-index:{i}" '
            f'filled="t" fillcolor="window [65]" stroked="t" strokecolor="windowText [64]" o:insetmode="auto">'
            f'<v:fill color2="window [65]"/><v:imagedata o:relid="rId{i}" o:title="{escape(o["filename"])}"/>'
            f'<x:ClientData ObjectType="Pict"><x:SizeWithCells/>'
            f'<x:Anchor>{c}, {x}, {r}, {y}, {c}, {x + w}, {r}, {y + h}</x:Anchor>'
            f'<x:CF>Pict</x:CF><x:AutoPict/></x:ClientData></v:shape>')
    files[f"xl/drawings/vmlDrawing{vml_no}.vml"] = (
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:x="urn:schemas-microsoft-com:office:excel">'
        '<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="1"/></o:shapelayout>'
        '<v:shapetype id="_x0000_t75" coordsize="21600,21600" o:spt="75" o:preferrelative="t" '
        'path="m@4@5l@4@11@9@11@9@5xe" filled="f" stroked="f"><v:stroke joinstyle="miter"/><v:formulas>'
        '<v:f eqn="if lineDrawn pixelLineWidth 0"/><v:f eqn="sum @0 1 0"/><v:f eqn="sum 0 0 @1"/>'
        '<v:f eqn="prod @2 1 2"/><v:f eqn="prod @3 21600 pixelWidth"/><v:f eqn="prod @3 21600 pixelHeight"/>'
        '<v:f eqn="sum @0 0 1"/><v:f eqn="prod @6 1 2"/><v:f eqn="prod @7 21600 pixelWidth"/>'
        '<v:f eqn="sum @8 21600 0"/><v:f eqn="prod @7 21600 pixelHeight"/><v:f eqn="sum @10 21600 0"/>'
        '</v:formulas><v:path o:extrusionok="f" gradientshapeok="t" o:connecttype="rect"/>'
        '<o:lock v:ext="edit" aspectratio="t"/></v:shapetype>' + "".join(shapes) + '</xml>').encode("utf-8")
    files[f"xl/drawings/_rels/vmlDrawing{vml_no}.vml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(vml_rels) + '</Relationships>').encode("utf-8")
    files[rels_name] = rels.encode("utf-8")

    # 시트 XML: legacyDrawing + oleObjects 를 올바른 위치에
    xml = files[sheet].decode("utf-8")
    m = re.match(r"(<\?xml[^>]*\?>\s*)?<worksheet\b[^>]*>", xml)
    root = m.group(0)
    add_ns = ""
    if 'xmlns:r=' not in root:
        add_ns += f' xmlns:r="{NS_R}"'
    if 'xmlns:x14=' not in root:
        add_ns += ' xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"'
    if 'xmlns:mc=' not in root:
        add_ns += ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    if 'xmlns:xdr=' not in root:
        add_ns += ' xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"'
    if add_ns:
        xml = xml.replace(root, root[:-1] + add_ns + ">", 1)
    block = f'<legacyDrawing r:id="{vml_rid}"/><oleObjects>' + "".join(ole_xml) + "</oleObjects>"
    pos = len(xml)
    for tag in ("<legacyDrawingHF", "<drawingHF", "<picture", "<oleObjects", "<controls", "<webPublishItems",
                "<tableParts", "<extLst", "</worksheet>"):
        i = xml.find(tag)
        if i >= 0:
            pos = min(pos, i)
    xml = xml[:pos] + block + xml[pos:]
    files[sheet] = xml.encode("utf-8")

    ct = files["[Content_Types].xml"].decode("utf-8")
    for ext, typ in (("bin", "application/vnd.openxmlformats-officedocument.oleObject"),
                     ("vml", "application/vnd.openxmlformats-officedocument.vmlDrawing"),
                     ("png", "image/png")):
        if f'Extension="{ext}"' not in ct:
            ct = ct.replace("</Types>", f'<Default Extension="{ext}" ContentType="{typ}"/></Types>')
    files["[Content_Types].xml"] = ct.encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        order = ["[Content_Types].xml"] + [n for n in files if n != "[Content_Types].xml"]
        for n in order:
            z.writestr(n, files[n])
    with open(path, "wb") as f:
        f.write(buf.getvalue())
