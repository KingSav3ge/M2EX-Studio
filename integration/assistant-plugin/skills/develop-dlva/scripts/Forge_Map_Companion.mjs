// DLVA Forge 0.6.0 original standalone map companion. Node 22.13+.
// Save in a working folder; outputs stay beside this file under outputs/map-changesets.
// Original, bounded native-file editor. No third-party editor source is bundled.
const nativeEditorVersion = '1.0.0';
const nativeMaxBytes = 8 * 1024 * 1024;
const nativeSha = /^[0-9a-f]{64}$/;
const nativeBaseline = /^[0-9a-f]{40}$/;
function nativeRequire(ok, message) { if (!ok) throw new Error(message); }
function nativePath(value) {
  nativeRequire(typeof value === 'string' && value.length < 240, 'Choose a supported data-relative target path.');
  nativeRequire(!value.includes('\\') && !value.includes(':') && !value.split('/').some(p => !p || p === '.' || p === '..'), 'Unsafe or noncanonical target path.');
  nativeRequire(value === 'data/export_descr_unit.txt' || /^data\/world\/maps\/campaign\/[A-Za-z0-9_-]{1,80}\/descr_strat\.txt$/.test(value), 'Only export_descr_unit.txt and campaign descr_strat.txt are supported.');
  return value;
}
function nativeOptions(options) {
  nativeRequire(options && ['M2TW', 'M2EX'].includes(options.engine), 'Select M2TW or M2EX. RTW syntax is not supported in this milestone.');
  nativeRequire(nativeBaseline.test(options.baseline ?? ''), 'Enter the 40-character comparison source commit.');
}
function decodeNative(bytes) {
  nativeRequire(bytes instanceof Uint8Array && bytes.length > 0 && bytes.length <= nativeMaxBytes, 'Native files must be nonempty and at most 8 MiB.');
  let encoding = 'utf-8', bom = false, body = bytes;
  if (bytes[0] === 255 && bytes[1] === 254) { encoding = 'utf-16le'; bom = true; body = bytes.subarray(2); nativeRequire(body.length % 2 === 0, 'Truncated UTF-16LE file.'); }
  else if (bytes[0] === 254 && bytes[1] === 255) throw new Error('UTF-16BE is unsupported. Export a UTF-8 or UTF-16LE copy.');
  else if (bytes[0] === 239 && bytes[1] === 187 && bytes[2] === 191) { bom = true; body = bytes.subarray(3); }
  let text;
  try { text = new TextDecoder(encoding, { fatal: true, ignoreBOM: true }).decode(body); } catch { throw new Error('Invalid encoding. This editor accepts UTF-8 or BOM-marked UTF-16LE; legacy encodings must be converted explicitly.'); }
  nativeRequire(!text.includes('\0') && !/[\u0001-\u0008\u000b\u000c\u000e-\u001f]/.test(text), 'Binary or control bytes are not native text.');
  nativeRequire(!text.trimStart().startsWith('version https://git-lfs.github.com/spec/v1'), 'Git LFS pointer detected. Load the actual native bytes.');
  nativeRequire(!/\r(?!\n)/.test(text) && !(text.includes('\r\n') && /(?<!\r)\n/.test(text)), 'Mixed or unsupported line endings. Use a consistent LF or CRLF copy.');
  nativeRequire(!/[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/u.test(text), 'Unpaired Unicode surrogate.');
  return { text, encoding, bom, newline: text.includes('\r\n') ? '\r\n' : '\n' };
}
function encodeNative(text, encoding, bom) {
  let out;
  if (encoding === 'utf-8') { const body = new TextEncoder().encode(text); out = new Uint8Array(body.length + (bom ? 3 : 0)); if (bom) out.set([239,187,191]); out.set(body, bom ? 3 : 0); }
  else { nativeRequire(encoding === 'utf-16le' && bom === true, 'Unsupported encoding declaration.'); out = new Uint8Array(text.length * 2 + 2); out.set([255,254]); for (let i = 0; i < text.length; i++) { out[2+i*2] = text.charCodeAt(i) & 255; out[3+i*2] = text.charCodeAt(i) >> 8; } }
  nativeRequire(out.length <= nativeMaxBytes, 'Edited file exceeds 8 MiB.');
  return out;
}
function nativeParts(line) {
  nativeRequire(line.length <= 16384, 'A native line exceeds 16,384 characters.');
  const content = line.split(';', 1)[0];
  const match = /^([ \t]*)([A-Za-z_][A-Za-z_0-9]*)(?:([ \t]+)(.*?))?[ \t]*$/.exec(content);
  if (!content.trim()) return null;
  nativeRequire(match, 'Malformed native directive: ' + content.slice(0, 80));
  const offset = match[1].length + match[2].length + (match[3]?.length ?? 0);
  const raw = match[4] ?? '';
  const tokens = []; let position = 0;
  for (const piece of raw.split(',')) {
    const leading = piece.length - piece.trimStart().length;
    tokens.push({ value: piece.trim(), start: offset + position + leading, end: offset + position + piece.trimEnd().length }); position += piece.length + 1;
  }
  return { key: match[2].toLowerCase(), raw, offset, tokens };
}
function nativeField(fields, line, part, index, record, key, label, min, max, choices = null, numberType = 'integer') {
  const token = part.tokens[index]; nativeRequire(token?.value, 'Missing ' + label + ' in ' + record + '.');
  const f = { id: record + '/' + key, record, key, label, line, start: token.start, end: token.end, value: token.value, min, max, choices, numberType };
  validateNativeValue(f, f.value); fields.push(f);
}
function nativeSpaceField(fields, line, part, index, record, key, label, min, max, choices = null) {
  const token = [...part.raw.matchAll(/\S+/g)][index]; nativeRequire(token, 'Missing ' + label + '.');
  const f = { id: record + '/' + key, record, key, label, line, start: part.offset + token.index, end: part.offset + token.index + token[0].length, value: token[0], min, max, choices, numberType: 'integer' };
  validateNativeValue(f, f.value); fields.push(f);
}
function validateNativeValue(field, value) {
  nativeRequire(typeof value === 'string' && value.length > 0 && value.length <= 32 && value === value.trim(), 'Enter a bounded field value.');
  if (field.choices) nativeRequire(field.choices.includes(value), 'Choose one of: ' + field.choices.join(', ') + '.');
  else {
    nativeRequire((field.numberType === 'decimal' ? /^\d+(?:\.\d+)?$/ : /^-?\d+$/).test(value), field.label + ' must be a native ' + field.numberType + '.');
    const number = Number(value);
    nativeRequire(Number.isFinite(number) && number >= field.min && number <= field.max && (field.numberType === 'decimal' || Number.isSafeInteger(number)), field.label + ' must be between ' + field.min + ' and ' + field.max + '.');
  }
}
function parseNativeUnits(lines) {
  const records = [], fields = [], identities = new Set(); let record = null, seen = null;
  for (let line = 0; line < lines.length; line++) {
    const part = nativeParts(lines[line]); if (!part) continue;
    if (part.key === 'type') {
      const id = part.raw.trim();
      nativeRequire(id && id.length <= 200 && !identities.has(id.toLowerCase()), 'Missing or duplicate unit type: ' + id);
      identities.add(id.toLowerCase()); record = { id, line: line + 1, kind: 'Unit' }; records.push(record); seen = new Set();
      nativeRequire(records.length <= 10000, 'At most 10,000 unit records are supported.'); continue;
    }
    nativeRequire(record, 'Unit directives must follow a type record.');
    if (!['soldier', 'stat_health', 'stat_mental', 'stat_cost'].includes(part.key)) continue;
    nativeRequire(!seen.has(part.key), 'Duplicate ' + part.key + ' in ' + record.id + '.'); seen.add(part.key);
    const add = (index, key, label, min, max) => nativeField(fields, line, part, index, record.id, key, label, min, max);
    if (part.key === 'soldier') { nativeRequire(part.tokens.length === 4, 'soldier requires model, count, extras and mass.'); add(1, 'soldiers', 'Soldiers', 1, 10000); }
    if (part.key === 'stat_health') { nativeRequire(part.tokens.length === 2, 'stat_health requires soldier and mount health.'); add(0, 'health', 'Soldier health', 1, 10000); add(1, 'mount_health', 'Mount health', 0, 10000); }
    if (part.key === 'stat_mental') { nativeRequire(part.tokens.length >= 3 && part.tokens.length <= 4, 'Unsupported stat_mental shape.'); add(0, 'morale', 'Morale', 0, 10000); }
    if (part.key === 'stat_cost') {
      nativeRequire(part.tokens.length >= 6 && part.tokens.length <= 8, 'stat_cost requires 6 to 8 native values.');
      part.tokens.forEach((token, i) => nativeRequire(/^\d+$/.test(token.value) && Number.isSafeInteger(Number(token.value)) && Number(token.value) <= 10000000, 'Invalid stat_cost value ' + (i + 1) + '.'));
      add(0, 'recruit_turns', 'Recruitment turns', 0, 10000); add(1, 'recruit_cost', 'Recruitment cost', 0, 10000000); add(2, 'upkeep', 'Upkeep', 0, 10000000);
    }
  }
  nativeRequire(records.length > 0 && fields.length > 0, 'No editable native unit records were found.');
  return { records, fields, scope: 'Existing unit soldier count, health, morale and recruitment costs. Other directives are preserved without full semantic validation.' };
}
function parseNativeCampaign(lines) {
  const records = [{ id: '$campaign', kind: 'Campaign', line: 1 }], fields = [], factions = new Set(), seen = new Set();
  let faction = null, depth = 0, campaign = null;
  for (let line = 0; line < lines.length; line++) {
    const code = lines[line].split(';', 1)[0]; let quoted = false;
    for (const c of code) { if (c === '"') quoted = !quoted; if (!quoted && c === '{') depth++; if (!quoted && c === '}') depth--; nativeRequire(depth >= 0, 'Unbalanced campaign braces at line ' + (line + 1) + '.'); }
    nativeRequire(!quoted, 'Unclosed campaign quote at line ' + (line + 1) + '.');
    nativeRequire(lines[line].length <= 16384, 'A campaign line exceeds 16,384 characters.');
    if (depth !== 0 || !/^[ \t]*(campaign|start_date|end_date|timescale|faction|denari|denari_kings_purse)\b/i.test(code)) continue;
    const part = nativeParts(lines[line]);
    if (part.key === 'campaign') { nativeRequire(campaign === null && /^[A-Za-z0-9_-]{1,80}$/.test(part.raw.trim()), 'Missing or duplicate campaign identifier.'); campaign = part.raw.trim(); continue; }
    if (part.key === 'faction') {
      faction = part.tokens[0]?.value; nativeRequire(/^[A-Za-z0-9_-]{1,80}$/.test(faction ?? '') && !factions.has(faction.toLowerCase()), 'Invalid or duplicate campaign faction.');
      factions.add(faction.toLowerCase()); records.push({ id: faction, kind: 'Faction treasury', line: line + 1 }); continue;
    }
    const global = ['start_date', 'end_date', 'timescale'].includes(part.key), id = global ? '$campaign' : faction;
    nativeRequire(id && !seen.has(id + '/' + part.key), 'Missing faction or duplicate ' + part.key + '.'); seen.add(id + '/' + part.key);
    if (part.key === 'start_date' || part.key === 'end_date') {
      nativeRequire(part.raw.trim().split(/\s+/).length === 2, 'Dates require year and summer/winter.');
      nativeSpaceField(fields, line, part, 0, id, part.key + '_year', part.key === 'start_date' ? 'Start year' : 'End year', -2147483648, 2147483647);
      nativeSpaceField(fields, line, part, 1, id, part.key + '_season', part.key === 'start_date' ? 'Start season' : 'End season', null, null, ['summer', 'winter']);
    } else if (part.key === 'timescale') nativeField(fields, line, part, 0, id, 'timescale', 'Years per turn', 0.01, 1000, null, 'decimal');
    else { nativeRequire(part.tokens.length === 1, 'Treasury requires one integer.'); nativeField(fields, line, part, 0, id, part.key, part.key === 'denari' ? 'Treasury' : 'King’s purse', -2147483648, 2147483647); }
  }
  nativeRequire(depth === 0 && campaign !== null && fields.some(f => f.key === 'start_date_year') && fields.some(f => f.key === 'end_date_year'), 'Campaign must have balanced braces, campaign ID, start_date and end_date.');
  const find = key => fields.find(f => f.record === '$campaign' && f.key === key)?.value;
  const season = value => value === 'winter' ? 1 : 0;
  nativeRequire(Number(find('start_date_year')) * 2 + season(find('start_date_season')) <= Number(find('end_date_year')) * 2 + season(find('end_date_season')), 'Campaign start must not be after its end.');
  return { records, fields, campaign, scope: 'Campaign dates, years per turn and existing faction treasuries. Armies, settlements, ownership, scripts and other directives are preserved without full semantic validation.' };
}
function parseNative(text, path, options) {
  nativePath(path); nativeOptions(options);
  nativeRequire(typeof text === 'string' && text.length <= nativeMaxBytes && !text.includes('\0'), 'Invalid native text.');
  const lines = text.split(/\r?\n/); nativeRequire(lines.length <= 150000, 'At most 150,000 native lines are supported.');
  const kind = path.endsWith('/export_descr_unit.txt') ? 'units' : 'campaign';
  const parsed = kind === 'units' ? parseNativeUnits(lines) : parseNativeCampaign(lines);
  nativeRequire(new Set(parsed.fields.map(f => f.id)).size === parsed.fields.length, 'Ambiguous editable field identity.');
  return { ...parsed, kind, text, lines, path, ...options };
}
function openNative(bytes, path, options) {
  const codec = decodeNative(bytes), doc = parseNative(codec.text, path, options);
  nativeRequire(encodeNative(codec.text, codec.encoding, codec.bom).every((b, i) => b === bytes[i]), 'Input cannot be preserved byte-exactly.');
  return { ...doc, ...codec, originalText: codec.text };
}
function createNativeSession(document) {
  let doc = document; const undo = [], redo = [];
  const reparse = text => ({ ...doc, ...parseNative(text, doc.path, { engine: doc.engine, baseline: doc.baseline }) });
  return {
    get document() { return doc; },
    get canUndo() { return undo.length > 0; }, get canRedo() { return redo.length > 0; },
    set(fieldId, value) {
      const field = doc.fields.find(f => f.id === fieldId); nativeRequire(field, 'This field no longer exists. Reopen the file.');
      validateNativeValue(field, value); if (value === field.value) return false;
      nativeRequire(undo.length < 200, 'This session reached 200 edits. Export and reopen before continuing.');
      const lines = [...doc.lines], before = lines[field.line];
      lines[field.line] = before.slice(0, field.start) + value + before.slice(field.end);
      const next = reparse(lines.join(doc.newline)); encodeNative(next.text, doc.encoding, doc.bom);
      undo.push({ line: field.line, before, after: lines[field.line] }); redo.length = 0; doc = next; return true;
    },
    undo() { if (!undo.length) return; const edit = undo[undo.length - 1], lines = [...doc.lines]; lines[edit.line] = edit.before; const next = reparse(lines.join(doc.newline)); undo.pop(); redo.push(edit); doc = next; },
    redo() { if (!redo.length) return; const edit = redo[redo.length - 1], lines = [...doc.lines]; lines[edit.line] = edit.after; const next = reparse(lines.join(doc.newline)); redo.pop(); undo.push(edit); doc = next; },
    diff() { const original = doc.originalText.split(/\r?\n/); return doc.lines.flatMap((line, i) => line === original[i] ? [] : [{ line: i + 1, before: original[i], after: line }]); },
  };
}
async function nativeDigest(bytes) { return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), b => b.toString(16).padStart(2, '0')).join(''); }
function nativeBase64(bytes) { let s = ''; for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192)); return btoa(s); }
function nativeUnbase64(value) {
  nativeRequire(typeof value === 'string' && value.length > 0 && value.length % 4 === 0 && value.length <= Math.ceil(nativeMaxBytes / 3) * 4, 'Invalid or oversized file payload.');
  const padding = value.endsWith('==') ? 2 : value.endsWith('=') ? 1 : 0;
  nativeRequire(!/[^A-Za-z0-9+/]/.test(value.slice(0, value.length - padding)), 'Invalid base64 file payload.');
  const s = atob(value); nativeRequire(s.length > 0 && s.length <= nativeMaxBytes, 'Invalid payload size.');
  return Uint8Array.from(s, c => c.charCodeAt(0));
}
async function exportNativeChangeset(session, expectedBaseline) {
  const doc = session.document; nativeRequire(doc.baseline === expectedBaseline, 'Comparison baseline changed. Reimport before exporting.');
  nativeRequire(session.diff().length > 0, 'No changes to export.');
  const before = encodeNative(doc.originalText, doc.encoding, doc.bom), after = encodeNative(doc.text, doc.encoding, doc.bom);
  return { schema: 'dlva-editor-changeset/1', editor_version: nativeEditorVersion, comparison_baseline: doc.baseline, engine: doc.engine, scope: 'selected-native-file', file: { path: doc.path, encoding: doc.encoding, bom: doc.bom, original_bytes: before.length, original_sha256: await nativeDigest(before), output_bytes: after.length, output_sha256: await nativeDigest(after), original_base64: nativeBase64(before), output_base64: nativeBase64(after) } };
}
function nativeKeys(value, keys, label) { nativeRequire(value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).sort().join('|') === [...keys].sort().join('|'), 'Invalid ' + label + ' fields.'); }
async function validateNativeChangeset(change, expectedBaseline) {
  nativeKeys(change, ['schema','editor_version','comparison_baseline','engine','scope','file'], 'changeset');
  nativeRequire(change.schema === 'dlva-editor-changeset/1' && change.editor_version === nativeEditorVersion && change.scope === 'selected-native-file', 'Unsupported changeset schema or scope.');
  nativeOptions({ engine: change.engine, baseline: change.comparison_baseline });
  nativeRequire(change.comparison_baseline === expectedBaseline, 'Changeset comparison baseline mismatch.');
  const f = change.file;
  nativeKeys(f, ['path','encoding','bom','original_bytes','original_sha256','output_bytes','output_sha256','original_base64','output_base64'], 'file');
  nativePath(f.path); nativeRequire(nativeSha.test(f.original_sha256) && nativeSha.test(f.output_sha256), 'Invalid file SHA-256.');
  const before = nativeUnbase64(f.original_base64), after = nativeUnbase64(f.output_base64);
  nativeRequire(f.original_bytes === before.length && f.output_bytes === after.length && await nativeDigest(before) === f.original_sha256 && await nativeDigest(after) === f.output_sha256, 'Changeset file size or SHA-256 mismatch.');
  const original = openNative(before, f.path, { engine: change.engine, baseline: expectedBaseline }), edited = openNative(after, f.path, { engine: change.engine, baseline: expectedBaseline });
  nativeRequire(original.encoding === f.encoding && original.bom === f.bom && edited.encoding === f.encoding && edited.bom === f.bom && original.newline === edited.newline, 'Changeset encoding or line ending mismatch.');
  nativeRequire(original.records.map(r => r.id).join('\0') === edited.records.map(r => r.id).join('\0'), 'Record identities changed outside supported edits.');
  // Replay only allowlisted field edits; this rejects changes hidden in unmodelled lines.
  const replayLines = [...original.lines];
  nativeRequire(original.fields.length === edited.fields.length, 'Editable field set changed.');
  const editedFields = new Map(edited.fields.map(f => [f.id, f]));
  const differences = original.fields.filter(f => f.value !== editedFields.get(f.id)?.value);
  differences.sort((a,b) => b.line - a.line || b.start - a.start);
  for (const field of differences) {
    const value = editedFields.get(field.id)?.value;
    nativeRequire(typeof value === 'string', 'Editable field was removed.');
    validateNativeValue(field, value);
    replayLines[field.line] = replayLines[field.line].slice(0, field.start) + value + replayLines[field.line].slice(field.end);
  }
  nativeRequire(replayLines.join(original.newline) === edited.text, 'Changeset includes unsupported native changes.');
  return { before, after, diff: replayLines.flatMap((line,i) => line === original.lines[i] ? [] : [{line:i+1,before:original.lines[i],after:line}]), path: f.path };
}
async function applyNativeChangeset(bytes, change, expectedBaseline, rollback = false) {
  const valid = await validateNativeChangeset(change, expectedBaseline), expected = rollback ? valid.after : valid.before;
  nativeRequire(bytes instanceof Uint8Array && bytes.length === expected.length && await nativeDigest(bytes) === await nativeDigest(expected), 'Native input changed since preview. Refusing a stale ' + (rollback ? 'rollback' : 'apply') + '.');
  return new Uint8Array(rollback ? valid.before : valid.after);
}
function createNativeImportSession() {
  let sequence = 0;
  return {
    cancel() { sequence++; },
    async load(file, path, options) {
      const current = ++sequence; nativeOptions(options); nativePath(path);
      nativeRequire(file && Number.isSafeInteger(file.size) && file.size > 0 && file.size <= nativeMaxBytes && typeof file.arrayBuffer === 'function', 'Choose a native text file of at most 8 MiB.');
      const bytes = new Uint8Array(await file.arrayBuffer()); if (current !== sequence) return null;
      nativeRequire(bytes.length === file.size, 'Selected file size changed during import.');
      return createNativeSession(openNative(bytes, path, options));
    },
  };
}

// Original bounded native map implementation. No native-editor program code/assets.
const mapEditorVersion = '1.0.0';
const mapMaxBytes = 36 * 1024 * 1024;
const mapMaxPixels = 10000000;
const mapTextMaxBytes = 2 * 1024 * 1024;
const mapFooterSignature = 'TRUEVISION-XFILE.\0';
function regionMapRequire(ok, message) { if (!ok) throw new Error(message); }
function regionMapInteger(value, min, max, label) { regionMapRequire(Number.isSafeInteger(value) && value >= min && value <= max, label + ' must be an integer between ' + min + ' and ' + max + '.'); return value; }
function regionMapKey(rgb) { return rgb[0] * 65536 + rgb[1] * 256 + rgb[2]; }
function regionMapRgb(key) { return [key >>> 16 & 255, key >>> 8 & 255, key & 255]; }
function regionMapColor(rgb) {
  regionMapRequire(Array.isArray(rgb) && rgb.length === 3, 'An RGB colour needs three channels.');
  rgb.forEach(v => regionMapInteger(v, 0, 255, 'RGB channel')); return regionMapKey(rgb);
}
function regionMapText(bytes) {
  regionMapRequire(bytes instanceof Uint8Array && bytes.length <= mapTextMaxBytes, 'Map text files must be at most 2 MiB.');
  return decodeNative(bytes).text;
}
function regionMapPaths(folder) {
  regionMapRequire(typeof folder === 'string' && folder === folder.trim() && !/[\u0000-\u0020\\:]/.test(folder) && /^(?:data\/world\/maps\/base|data\/world\/maps\/campaign\/[A-Za-z0-9_-]{1,80})$/.test(folder), 'Choose a canonical base-map or campaign-map data folder.');
  return { map:folder + '/map_regions.tga', regions:folder + '/descr_regions.txt', terrain:folder + '/descr_terrain.txt' };
}
function regionMapOptions(options) {
  regionMapRequire(options && ['M2TW','M2EX'].includes(options.engine), 'Select M2TW or M2EX; RTW map editing is not supported here.');
  regionMapRequire(typeof options.baseline==='string' && options.baseline.length===40 && /^[0-9a-f]{40}$/.test(options.baseline), 'Enter a 40-character comparison source commit.');
  regionMapPaths(options.folder);
  regionMapRequire(Array.isArray(options.seaColors) && options.seaColors.length >= 1 && options.seaColors.length <= 32, 'Declare 1 to 32 sea RGB colours for this project.');
  const sea = options.seaColors.map(regionMapColor);
  regionMapRequire(new Set(sea).size === sea.length && sea.every(k => k !== 0 && k !== 0xffffff), 'Sea colours must be unique and cannot use city/port marker colours.');
}
function decodeRegionTga(input) {
  regionMapRequire(input instanceof Uint8Array && input.length >= 18 && input.length <= mapMaxBytes, 'TGA input must be between 18 bytes and 36 MiB.');
  const prefix = new TextDecoder('utf-8').decode(input.subarray(0,200));
  regionMapRequire(!prefix.trimStart().startsWith('version https://git-lfs.github.com/spec/v1'), 'Git LFS pointer detected. Load actual TGA bytes.');
  const view = new DataView(input.buffer,input.byteOffset,input.byteLength), type = input[2], depth = input[16], descriptor = input[17];
  regionMapRequire(input[1] === 0 && input.subarray(3,8).every(v => v === 0), 'Colour-mapped TGA images are unsupported.');
  regionMapRequire(type === 2 || type === 10, 'Only uncompressed or RLE true-colour TGA types 2 and 10 are supported.');
  regionMapRequire(depth === 24 || depth === 32, 'Only 24-bit RGB and 32-bit RGBA TGA are supported.');
  regionMapRequire((descriptor & 0xc0) === 0 && (depth === 24 ? (descriptor & 15) === 0 : [0,8].includes(descriptor & 15)), 'Unsupported TGA attribute/interleave descriptor.');
  const width = view.getUint16(12,true), height = view.getUint16(14,true), count = width * height, stride = depth / 8;
  regionMapInteger(width,1,8192,'TGA width'); regionMapInteger(height,1,8192,'TGA height');
  regionMapRequire(count <= mapMaxPixels, 'This milestone supports at most 10,000,000 pixels.');
  const start = 18 + input[0]; regionMapRequire(start <= input.length, 'Truncated TGA image ID.');
  const pixels = new Uint8Array(count * 4); let position = start, pixel = 0;
  const top = (descriptor & 32) !== 0, right = (descriptor & 16) !== 0;
  function copyPixel(source) {
    const column = pixel % width, row = Math.floor(pixel / width), x = right ? width - 1 - column : column, y = top ? row : height - 1 - row;
    const target = (y * width + x) * 4;
    pixels[target] = input[source+2]; pixels[target+1] = input[source+1]; pixels[target+2] = input[source]; pixels[target+3] = stride === 4 ? input[source+3] : 255; pixel++;
  }
  if (type === 2) {
    regionMapRequire(position + count * stride <= input.length, 'Truncated TGA pixel data.');
    while (pixel < count) { copyPixel(position); position += stride; }
  } else {
    while (pixel < count) {
      regionMapRequire(position < input.length, 'Truncated TGA RLE packet header.');
      const header = input[position++], run = (header & 127) + 1;
      regionMapRequire(pixel + run <= count, 'TGA RLE packet exceeds image dimensions.');
      const needed = (header & 128) ? stride : run * stride;
      regionMapRequire(position + needed <= input.length, 'Truncated TGA RLE packet data.');
      for (let i=0;i<run;i++) copyPixel(position + ((header & 128) ? 0 : i * stride));
      position += needed;
    }
  }
  let footer = false;
  if (position !== input.length) {
    regionMapRequire(input.length - position === 26, 'Unsupported TGA extension/trailer; this milestone preserves simple native TGA files only.');
    const signature = String.fromCharCode(...input.subarray(position+8));
    regionMapRequire(signature === mapFooterSignature && view.getUint32(position,true) === 0 && view.getUint32(position+4,true) === 0, 'Unsupported or malformed TGA v2 metadata footer.');
    footer = true;
  }
  return { width,height,depth,type,descriptor,start,footer,top,right,xOrigin:view.getUint16(8,true),yOrigin:view.getUint16(10,true),pixels,originalBytes:new Uint8Array(input) };
}
function encodeRegionTga(image, pixels = image.pixels) {
  regionMapRequire(pixels instanceof Uint8Array && pixels.length === image.width * image.height * 4, 'Invalid map pixel buffer.');
  const stride = image.depth / 8, length = image.start + image.width * image.height * stride + (image.footer ? 26 : 0);
  regionMapRequire(length <= mapMaxBytes, 'Uncompressed edited TGA would exceed 36 MiB.');
  const out = new Uint8Array(length); out.set(image.originalBytes.subarray(0,image.start)); out[2] = 2;
  let target = image.start;
  for (let row=0;row<image.height;row++) for (let col=0;col<image.width;col++) {
    const x = image.right ? image.width - 1 - col : col, y = image.top ? row : image.height - 1 - row, index = (y * image.width + x) * 4;
    out[target++] = pixels[index+2]; out[target++] = pixels[index+1]; out[target++] = pixels[index]; if (stride === 4) out[target++] = pixels[index+3];
  }
  if (image.footer) out.set(image.originalBytes.subarray(image.originalBytes.length-26),length-26);
  return out;
}
function parseMapTerrain(bytes) {
  const text = regionMapText(bytes).split(/\r?\n/).map(line => line.split(';',1)[0]).join('\n');
  const blocks = [...text.matchAll(/\bdimensions\s*\{([^{}]*)\}/g)];
  regionMapRequire(blocks.length === 1 && [...text.matchAll(/\bdimensions\b/g)].length === 1, 'descr_terrain must contain one supported dimensions block.');
  const tokens = blocks[0][1].trim().split(/\s+/); regionMapRequire(tokens.length === 4, 'Dimensions must contain exactly width and height.');
  const values = new Map();
  for (let i=0;i<tokens.length;i+=2) {
    regionMapRequire(['width','height'].includes(tokens[i]) && !values.has(tokens[i]) && /^\d+$/.test(tokens[i+1]), 'Malformed or duplicate terrain dimension.');
    values.set(tokens[i],Number(tokens[i+1]));
  }
  return { width:regionMapInteger(values.get('width'),1,8192,'Terrain width'),height:regionMapInteger(values.get('height'),1,8192,'Terrain height') };
}
function parseMapRegions(bytes, seaColors) {
  const text = regionMapText(bytes), lines = text.split(/\r?\n/).map(line => line.split(';',1)[0].trim()).filter(Boolean);
  regionMapRequire(lines.length <= 120000 && lines.every(line => line.length <= 16384), 'Region definitions exceed this milestone’s text limits.');
  const records = [], ids = new Set(), settlements = new Set(), colors = new Set(), sea = new Set(seaColors.map(regionMapColor));
  const identifier = value => typeof value === 'string' && /^[\p{L}\p{N}_-]{1,200}$/u.test(value);
  let i = 0;
  while (i < lines.length) {
    const id = lines[i++]; regionMapRequire(identifier(id) && !ids.has(id.toLowerCase()), 'Invalid or duplicate region ID: ' + id); ids.add(id.toLowerCase());
    if (/^legion\s*:/i.test(lines[i] ?? '')) { regionMapRequire(/^legion\s*:\s*[\p{L}\p{N}_-]{1,200}$/iu.test(lines[i]), 'Malformed optional M2EX legion line.'); i++; }
    const fields = lines.slice(i,i+7); regionMapRequire(fields.length === 7, 'Truncated region record: ' + id); i += 7;
    const [settlement,faction,rebels,rgbText,resources,triumph,farming] = fields;
    const cityless = settlement === 'wasteland';
    regionMapRequire(identifier(settlement) && (cityless || !settlements.has(settlement.toLowerCase())) && identifier(faction) && identifier(rebels), 'Invalid or duplicate settlement/faction/rebel field: ' + id); settlements.add(settlement.toLowerCase());
    regionMapRequire(/^\d{1,3}\s+\d{1,3}\s+\d{1,3}$/.test(rgbText), 'Region RGB requires three integer channels: ' + id);
    const rgb = rgbText.split(/\s+/).map(Number), key = regionMapColor(rgb);
    regionMapRequire(!colors.has(key) && key !== 0 && key !== 0xffffff && !sea.has(key), 'Duplicate/reserved/sea region RGB: ' + id); colors.add(key);
    regionMapRequire(/^[\p{L}\p{N}_-]+(?:\s*,\s*[\p{L}\p{N}_-]+)*$/u.test(resources) && /^\d+$/.test(triumph) && /^\d+$/.test(farming), 'Malformed region resources or numeric fields: ' + id);
    regionMapInteger(Number(triumph),0,2147483647,'Region triumph value');regionMapInteger(Number(farming),0,2147483647,'Region farming value');
    regionMapRequire(/^religions\s*\{/.test(lines[i] ?? ''), 'M2TW/M2EX religion block required: ' + id);
    let religions = lines[i++]; while (!religions.includes('}') && i < lines.length && religions.length <= 16384) religions += ' ' + lines[i++];
    const religionMatch = /^religions\s*\{([^{}]*)\}$/.exec(religions); regionMapRequire(religionMatch, 'Malformed religion block: ' + id);
    const pairs = religionMatch[1].trim().split(/\s+/), names = new Set(); let total = 0;
    regionMapRequire(pairs.length >= 2 && pairs.length % 2 === 0, 'Malformed religion percentages: ' + id);
    for (let j=0;j<pairs.length;j+=2) {
      regionMapRequire(identifier(pairs[j]) && !names.has(pairs[j]) && /^\d+$/.test(pairs[j+1]), 'Invalid or duplicate religion: ' + id);
      names.add(pairs[j]); total += regionMapInteger(Number(pairs[j+1]),0,100,'Religion percentage');
    }
    regionMapRequire(total === 100, 'Religion percentages must total 100: ' + id);
    records.push({id,settlement,faction,rebels,rgb,key,cityless}); regionMapRequire(records.length <= 10000, 'At most 10,000 region definitions are supported.');
  }
  regionMapRequire(records.length > 0, 'No native region definitions found.'); return records;
}
function inspectRegionMap(image, regions, terrain, seaColors) {
  const palette = new Map(regions.map(r => [r.key,r])), sea = new Set(seaColors.map(regionMapColor)), counts = new Map(regions.map(r => [r.key,0])), unknown = new Map();
  let unknownPixels = 0, seaPixels = 0, cityPixels = 0, portPixels = 0;
  for (let p=0;p<image.width*image.height;p++) {
    const offset = p*4, key = image.pixels[offset]*65536 + image.pixels[offset+1]*256 + image.pixels[offset+2];
    if (palette.has(key)) counts.set(key,counts.get(key)+1);
    else if (key === 0) cityPixels++;
    else if (key === 0xffffff) portPixels++;
    else if (sea.has(key)) seaPixels++;
    else {
      unknownPixels++;
      if (unknown.has(key)) unknown.get(key).pixels++;
      else if (unknown.size < 20) unknown.set(key,{rgb:regionMapRgb(key),x:p%image.width,y:Math.floor(p/image.width),pixels:1});
    }
  }
  const dimensionMatch = image.width === terrain.width && image.height === terrain.height,exportSizeSupported = image.start + image.width * image.height * (image.depth/8) + (image.footer?26:0) <= mapMaxBytes;
  return { valid:dimensionMatch && unknownPixels === 0 && exportSizeSupported,dimensionMatch,exportSizeSupported,unknownPixels,unknownSamples:[...unknown.values()],seaPixels,cityPixels,portPixels,counts,
    citylessRegions:regions.filter(r => r.cityless).length,citylessPixels:regions.filter(r => r.cityless).reduce((sum,r) => sum+counts.get(r.key),0),
    unpaintedRegions:regions.filter(r => counts.get(r.key) === 0).map(r => r.id),
    notice:'Checks cover declared dimensions and RGB identity. Marker association, connectivity, coastlines, other layers and engine compilation are not validated.' };
}
function openRegionMap(mapBytes, regionBytes, terrainBytes, options) {
  regionMapOptions(options);
  const image = decodeRegionTga(mapBytes), regions = parseMapRegions(regionBytes,options.seaColors), terrain = parseMapTerrain(terrainBytes);
  return { image,regions,terrain,report:inspectRegionMap(image,regions,terrain,options.seaColors),options:{...options,seaColors:options.seaColors.map(c => [...c])},regionBytes:new Uint8Array(regionBytes),terrainBytes:new Uint8Array(terrainBytes) };
}
function createRegionMapSession(document) {
  const pixels = document.image.pixels, originalPixels = new Uint8Array(pixels), palette = new Map(document.regions.map(r => [r.id,r])), byColor = new Map(document.regions.map(r => [r.key,r])), counts = new Map(document.report.counts);
  const initiallyPresent = new Set([...counts].filter(([,count]) => count > 0).map(([key]) => key)), changed = new Map(), undo = [], redo = [];
  const at = (x,y) => { regionMapInteger(x,0,document.image.width-1,'Image X'); regionMapInteger(y,0,document.image.height-1,'Image Y'); return y * document.image.width + x; };
  const keyAt = (buffer,index) => buffer[index*4]*65536 + buffer[index*4+1]*256 + buffer[index*4+2];
  function write(index,key) {
    const previous = keyAt(pixels,index), rgb = regionMapRgb(key); pixels.set(rgb,index*4);
    counts.set(previous,counts.get(previous)-1); counts.set(key,counts.get(key)+1);
    if (key === keyAt(originalPixels,index)) changed.delete(index); else changed.set(index,key);
  }
  return {
    get document(){return document;},get canUndo(){return undo.length>0;},get canRedo(){return redo.length>0;},
    inspect(x,y,original=false) {
      const index = at(x,y), key = keyAt(original?originalPixels:pixels,index), region = byColor.get(key);
      return {x,y,rgb:regionMapRgb(key),region:region?.id ?? null,kind:region?(region.cityless?'cityless backdrop':'region'):key===0?'city marker':key===0xffffff?'port marker':document.options.seaColors.some(c=>regionMapKey(c)===key)?'sea':'unknown'};
    },
    paint(x,y,regionId) {
      regionMapRequire(document.report.valid, 'Editing is held until dimension, region-colour and export-size checks pass.');
      const index = at(x,y), before = keyAt(pixels,index), target = palette.get(regionId);
      regionMapRequire(target, 'Choose an existing declared region.');
      regionMapRequire(byColor.has(before), 'City, port, sea and unknown pixels are protected.');
      regionMapRequire(!target.cityless && !byColor.get(before).cityless, 'Cityless backdrop regions are protected as both source and target.');
      if (before === target.key) return false;
      regionMapRequire(!initiallyPresent.has(before) || counts.get(before)>1, 'Cannot remove the last pixel of an originally visible region.');
      regionMapRequire(undo.length < 1000, 'Export/reopen after 1,000 pixel edit operations.');
      write(index,target.key); undo.push({index,before,after:target.key}); redo.length=0; return true;
    },
    undo(){if(!undo.length)return;const edit=undo.pop();write(edit.index,edit.before);redo.push(edit);},
    redo(){if(!redo.length)return;const edit=redo.pop();write(edit.index,edit.after);undo.push(edit);},
    diff(){return [...changed].sort((a,b)=>a[0]-b[0]).map(([index,key])=>({x:index%document.image.width,y:Math.floor(index/document.image.width),before:regionMapRgb(keyAt(originalPixels,index)),after:regionMapRgb(key),beforeRegion:byColor.get(keyAt(originalPixels,index))?.id,afterRegion:byColor.get(key)?.id}));},
    encode(){return changed.size?encodeRegionTga(document.image,pixels):new Uint8Array(document.image.originalBytes);},
    preview(original=false,maxSide=1000) {
      regionMapInteger(maxSide,1,1200,'Preview size'); const scale=Math.min(1,maxSide/document.image.width,maxSide/document.image.height),width=Math.max(1,Math.floor(document.image.width*scale)),height=Math.max(1,Math.floor(document.image.height*scale)),out=new Uint8ClampedArray(width*height*4),source=original?originalPixels:pixels;
      for(let y=0;y<height;y++)for(let x=0;x<width;x++){const src=(Math.min(document.image.height-1,Math.floor(y*document.image.height/height))*document.image.width+Math.min(document.image.width-1,Math.floor(x*document.image.width/width)))*4,dst=(y*width+x)*4;out[dst]=source[src];out[dst+1]=source[src+1];out[dst+2]=source[src+2];out[dst+3]=255;}
      return {width,height,pixels:out};
    }
  };
}
function regionMapBase64(bytes){let out='';for(let i=0;i<bytes.length;i+=8192)out+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(out);}
function regionMapUnbase64(value,max){
  regionMapRequire(typeof value==='string'&&value.length>0&&value.length%4===0&&value.length<=Math.ceil(max/3)*4,'Invalid or oversized map payload.');
  const padding=value.endsWith('==')?2:value.endsWith('=')?1:0;regionMapRequire(!/[^A-Za-z0-9+/]/.test(value.slice(0,value.length-padding)),'Invalid base64 map payload.');
  const decoded=atob(value),bytes=new Uint8Array(decoded.length);
  for(let i=0;i<decoded.length;i++)bytes[i]=decoded.charCodeAt(i);
  regionMapRequire(bytes.length<=max,'Invalid or oversized map payload.');return bytes;
}
function regionMapKeys(value,keys,label){regionMapRequire(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join('|')===[...keys].sort().join('|'),'Invalid '+label+' fields.');}
async function exportRegionMapChangeset(session,expectedBaseline) {
  const doc=session.document;regionMapRequire(doc.options.baseline===expectedBaseline,'Comparison baseline changed. Reimport the map.');
  const edits=session.diff();regionMapRequire(doc.report.valid&&edits.length>0,'A validated map with staged pixel edits is required.');
  const original=doc.image.originalBytes,output=session.encode(),paths=regionMapPaths(doc.options.folder);
  return {schema:'dlva-map-pixel-changeset/1',editor_version:mapEditorVersion,scope:'selected-region-map',engine:doc.options.engine,comparison_baseline:doc.options.baseline,folder:doc.options.folder,sea_colors:doc.options.seaColors.map(c=>[...c]),
    map:{path:paths.map,original_bytes:original.length,original_sha256:await nativeDigest(original),original_base64:regionMapBase64(original),output_bytes:output.length,output_sha256:await nativeDigest(output)},
    regions:{path:paths.regions,bytes:doc.regionBytes.length,sha256:await nativeDigest(doc.regionBytes),base64:regionMapBase64(doc.regionBytes)},
    terrain:{path:paths.terrain,bytes:doc.terrainBytes.length,sha256:await nativeDigest(doc.terrainBytes),base64:regionMapBase64(doc.terrainBytes)},
    edits:edits.map(e=>({x:e.x,y:e.y,before_rgb:e.before,after_rgb:e.after}))};
}
async function validateRegionMapChangeset(change,expectedBaseline) {
  regionMapKeys(change,['schema','editor_version','scope','engine','comparison_baseline','folder','sea_colors','map','regions','terrain','edits'],'map changeset');
  regionMapRequire(change.schema==='dlva-map-pixel-changeset/1'&&change.editor_version===mapEditorVersion&&change.scope==='selected-region-map','Unsupported map changeset schema/scope.');
  regionMapRequire(change.comparison_baseline===expectedBaseline,'Map changeset comparison baseline mismatch.');
  const options={engine:change.engine,baseline:change.comparison_baseline,folder:change.folder,seaColors:change.sea_colors};regionMapOptions(options);const paths=regionMapPaths(change.folder);
  regionMapKeys(change.map,['path','original_bytes','original_sha256','original_base64','output_bytes','output_sha256'],'map file');
  for(const name of ['regions','terrain'])regionMapKeys(change[name],['path','bytes','sha256','base64'],name+' file');
  regionMapRequire(change.map.path===paths.map&&change.regions.path===paths.regions&&change.terrain.path===paths.terrain,'Map bundle paths mismatch.');
  const before=regionMapUnbase64(change.map.original_base64,mapMaxBytes),regions=regionMapUnbase64(change.regions.base64,mapTextMaxBytes),terrain=regionMapUnbase64(change.terrain.base64,mapTextMaxBytes);
  regionMapRequire(change.map.original_bytes===before.length&&change.regions.bytes===regions.length&&change.terrain.bytes===terrain.length&&await nativeDigest(before)===change.map.original_sha256&&await nativeDigest(regions)===change.regions.sha256&&await nativeDigest(terrain)===change.terrain.sha256,'Map bundle size or SHA-256 mismatch.');
  const document=openRegionMap(before,regions,terrain,options);
  regionMapRequire(document.report.valid,'Map bundle validation failed.');
  regionMapRequire(Array.isArray(change.edits)&&change.edits.length>0&&change.edits.length<=1000,'A map changeset needs 1 to 1,000 distinct pixel edits.');
  const colors=new Map(document.regions.map(r=>[r.key,r.id])),cityless=new Set(document.regions.filter(r=>r.cityless).map(r=>r.key)),counts=new Map(document.report.counts),pixels=new Uint8Array(document.image.pixels),diff=[];let last=-1;
  for(const edit of change.edits){
    regionMapKeys(edit,['x','y','before_rgb','after_rgb'],'pixel edit');
    regionMapInteger(edit.x,0,document.image.width-1,'Image X');regionMapInteger(edit.y,0,document.image.height-1,'Image Y');
    const index=edit.y*document.image.width+edit.x,offset=index*4,at={rgb:[...document.image.pixels.subarray(offset,offset+3)]};regionMapRequire(index>last,'Pixel edits must be unique and in row order.');last=index;
    regionMapRequire(regionMapColor(edit.before_rgb)===regionMapKey(at.rgb),'Pixel original RGB mismatch.');
    const target=colors.get(regionMapColor(edit.after_rgb));regionMapRequire(target&&regionMapKey(edit.before_rgb)!==regionMapKey(edit.after_rgb),'Pixel target must be a different declared region.');
    const beforeKey=regionMapKey(at.rgb),afterKey=regionMapKey(edit.after_rgb);regionMapRequire(colors.has(beforeKey),'City, port, sea and unknown pixels are protected.');
    regionMapRequire(!cityless.has(beforeKey)&&!cityless.has(afterKey),'Cityless backdrop regions are protected as both source and target.');
    counts.set(beforeKey,counts.get(beforeKey)-1);counts.set(afterKey,counts.get(afterKey)+1);pixels.set(edit.after_rgb,index*4);
    diff.push({x:edit.x,y:edit.y,before:[...edit.before_rgb],after:[...edit.after_rgb],beforeRegion:colors.get(beforeKey),afterRegion:target});
  }
  for(const [key,count]of document.report.counts)regionMapRequire(count===0||counts.get(key)>0,'Cannot remove the last pixel of an originally visible region.');
  const after=encodeRegionTga(document.image,pixels);regionMapRequire(change.map.output_bytes===after.length&&await nativeDigest(after)===change.map.output_sha256,'Map output size or SHA-256 mismatch.');
  return {before,after,diff,path:paths.map};
}
async function applyRegionMapChangeset(input,change,expectedBaseline,rollback=false) {
  const valid=await validateRegionMapChangeset(change,expectedBaseline),expected=rollback?valid.after:valid.before;
  regionMapRequire(input instanceof Uint8Array&&input.length===expected.length&&await nativeDigest(input)===await nativeDigest(expected),'Map bytes changed since preview; refusing stale '+(rollback?'rollback':'apply')+'.');
  return new Uint8Array(rollback?valid.before:valid.after);
}
function createRegionMapImportSession(){
  let sequence=0;
  return {cancel(){sequence++;},async load(files,options){
    const current=++sequence;regionMapOptions(options);
    regionMapRequire(Array.isArray(files)&&files.length===3,'Choose map_regions.tga, descr_regions.txt and descr_terrain.txt together.');
    const expected=new Map([['map_regions.tga',mapMaxBytes],['descr_regions.txt',mapTextMaxBytes],['descr_terrain.txt',mapTextMaxBytes]]),byName=new Map();
    for(const file of files){regionMapRequire(file&&expected.has(file.name)&&!byName.has(file.name)&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=expected.get(file.name)&&typeof file.arrayBuffer==='function','Invalid, duplicate, missing or oversized map-bundle file.');byName.set(file.name,file);}
    const entries=await Promise.all([...expected].map(async([name])=>{const file=byName.get(name),bytes=new Uint8Array(await file.arrayBuffer());regionMapRequire(bytes.length===file.size,'Map file size changed during import.');return[name,bytes];}));
    if(current!==sequence)return null;
    const bytes=new Map(entries);return createRegionMapSession(openRegionMap(bytes.get('map_regions.tga'),bytes.get('descr_regions.txt'),bytes.get('descr_terrain.txt'),options));
  }};
}
function regionMapCanvasPoint(clientX,clientY,rectangle,width,height){
  regionMapRequire([clientX,clientY,rectangle.left,rectangle.top,rectangle.width,rectangle.height].every(Number.isFinite)&&rectangle.width>0&&rectangle.height>0,'Preview bounds are unavailable.');
  regionMapInteger(width,1,8192,'Map width');regionMapInteger(height,1,8192,'Map height');
  const x=Math.floor((clientX-rectangle.left)*width/rectangle.width),y=Math.floor((clientY-rectangle.top)*height/rectangle.height);
  regionMapRequire(x>=0&&x<width&&y>=0&&y<height,'Choose a pixel inside the preview.');return{x,y};
}
function createRegionMapExample(){
  const width=12,height=8,sea=[41,140,233],a=[110,70,40],b=[40,110,70],out=new Uint8Array(18+width*height*3),view=new DataView(out.buffer);
  out[2]=2;view.setUint16(12,width,true);view.setUint16(14,height,true);out[16]=24;out[17]=32;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    let rgb=x===0||y===0||x===width-1||y===height-1?sea:x<6?a:b;
    if(x===3&&y===3)rgb=[0,0,0];if(x===9&&y===5)rgb=[255,255,255];
    out.set([rgb[2],rgb[1],rgb[0]],18+(y*width+x)*3);
  }
  const regions='; Synthetic example, not a playable campaign\nForge_A\nForge_A_Town\nengland\nEngland_Rebels\n110 70 40\nnone\n5\n2\nreligions { catholic 100 }\nForge_B\nForge_B_Town\nfrance\nFrance_Rebels\n40 110 70\nnone\n5\n2\nreligions { catholic 100 }\n';
  const terrain='dimensions { width 12 height 8 }\n';
  const make=(name,bytes)=>({name,size:bytes.length,arrayBuffer:async()=>bytes.buffer});
  return[make('map_regions.tga',out),make('descr_regions.txt',new TextEncoder().encode(regions)),make('descr_terrain.txt',new TextEncoder().encode(terrain))];
}

// Original copy-only companion. No native source writes, listener, shell or library adapter.
import {readFile,lstat,realpath,mkdir,open} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const checkout=path.dirname(fileURLToPath(import.meta.url));
export const mapStagingRoot=path.join(checkout,'outputs','map-changesets');
export const mapChangesetMaxBytes=56*1024*1024;
const textMaxBytes=2*1024*1024;
async function physicalDirectories(directory){
  for(let current=directory;;current=path.dirname(current)){
    const stat=await lstat(current);
    if(stat.isSymbolicLink()||!stat.isDirectory())throw Error('Directories must be physical; links and reparse aliases are unsupported.');
    if(path.dirname(current)===current)break;
  }
}
async function boundedFile(file,max){
  const resolved=path.resolve(file);await physicalDirectories(path.dirname(resolved));
  const stat=await lstat(resolved);
  if(stat.isSymbolicLink()||!stat.isFile()||stat.nlink!==1||stat.size<1||stat.size>max)throw Error('Expected a bounded, nonempty, single-link physical input file.');
  const canonical=await realpath(resolved),bytes=new Uint8Array(await readFile(canonical));
  if(bytes.length!==stat.size||bytes.length>max)throw Error('Input size changed during read.');
  return{path:canonical,bytes};
}
function parseArguments(args){
  const [operation,...rest]=args;
  if(!['plan','apply-copy','rollback-copy'].includes(operation)||rest.length!==12)throw Error('Usage: map-changeset.mjs plan|apply-copy|rollback-copy --changeset <json> --input <tga> --regions <descr_regions.txt> --terrain <descr_terrain.txt> --baseline <40-hex-commit> --output-name <NEW-name.json|tga>');
  const values=new Map(),allowed=['--changeset','--input','--regions','--terrain','--baseline','--output-name'];
  for(let i=0;i<rest.length;i+=2){
    if(!allowed.includes(rest[i])||values.has(rest[i])||typeof rest[i+1]!=='string'||!rest[i+1])throw Error('Invalid, missing or duplicate argument.');
    values.set(rest[i],rest[i+1]);
  }
  const baseline=values.get('--baseline'),name=values.get('--output-name');
  if(!/^[0-9a-f]{40}$/.test(baseline)||baseline.length!==40)throw Error('Comparison baseline must be exactly 40 lowercase hexadecimal characters.');
  if(!/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.(?:json|tga)$/.test(name)||/^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\./i.test(name)||path.extname(name)!==(operation==='plan'?'.json':'.tga'))throw Error('Output name must be a new simple filename with the operation-specific .json or .tga extension.');
  return{operation,values,baseline,output:path.join(mapStagingRoot,name)};
}
async function ensureStaging(){
  // Each directory is checked before descending; no recursive mkdir through an alias.
  await physicalDirectories(checkout);
  for(const directory of [path.join(checkout,'outputs'),mapStagingRoot]){
    try{await mkdir(directory);}catch(error){if(error.code!=='EEXIST')throw error;}
    await physicalDirectories(directory);
  }
}
export async function runMapChangeset(args){
  const {operation,values,baseline,output}=parseArguments(args);
  const changeFile=await boundedFile(values.get('--changeset'),mapChangesetMaxBytes);
  const change=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(changeFile.bytes));
  const valid=await validateRegionMapChangeset(change,baseline);
  const [input,regions,terrain]=await Promise.all([
    boundedFile(values.get('--input'),mapMaxBytes),boundedFile(values.get('--regions'),textMaxBytes),boundedFile(values.get('--terrain'),textMaxBytes)
  ]);
  const regionsHash=await nativeDigest(regions.bytes),terrainHash=await nativeDigest(terrain.bytes);
  if(regionsHash!==change.regions.sha256||terrainHash!==change.terrain.sha256)throw Error('Selected region or terrain definitions changed since export.');
  const rollback=operation==='rollback-copy',expected=rollback?valid.after:valid.before,result=rollback?valid.before:valid.after,inputHash=await nativeDigest(input.bytes);
  if(input.bytes.length!==expected.length||inputHash!==await nativeDigest(expected))throw Error('Selected map bytes changed since export; refusing stale '+(rollback?'rollback':'apply')+'.');
  const receipt={schema:'dlva-map-staged-result/1',operation,comparison_baseline:baseline,target_path:valid.path,input_sha256:inputHash,result_sha256:await nativeDigest(result),regions_sha256:regionsHash,terrain_sha256:terrainHash,changed_pixels:valid.diff.length,diff:valid.diff,output_path:output,scope:'forge-staging-copy-only',input_modified:false,existing_files_modified:false,shared_library_written:false};
  await ensureStaging();
  if([input.path,regions.path,terrain.path,changeFile.path].some(p=>path.resolve(p).toLowerCase()===output.toLowerCase()))throw Error('Output must be separate from every selected input.');
  const handle=await open(output,'wx');
  try{await handle.writeFile(operation==='plan'?JSON.stringify(receipt,null,2)+'\n':result);await handle.sync();}finally{await handle.close();}
  return receipt;
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  runMapChangeset(process.argv.slice(2)).then(r=>console.log(JSON.stringify(r))).catch(error=>{console.error(error.message);process.exitCode=1;});
}
