"use strict";

const $ = id => document.getElementById(id);

const marketLabels = new Map([
  ["绯月", "緋月"], ["Mercari", "メルカリ"], ["Surugaya", "駿河屋"], ["ero-voice", "Seesaa Wiki"], ["煤炉", "メルカリ"], ["骏河屋", "駿河屋"], ["Sofmap", "ソフマップ"],
]);
const displayMarket = name => marketLabels.get(name) ?? name;
const markets = [...reviewDefaults.offers, "Yahoo!"];
const searchText = value => String(value).normalize("NFKC").toLowerCase().replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 96));
const unclassifiedCategory = "分类待确认";
const categories = {
  "广播剧": "ドラマ", "语音": "ボイス", "现场演出": "ライブ", "广播节目": "ラジオ",
  "歌曲与专辑": "アルバム", "其他音乐": "その他音楽", "原声带": "OST", "组合内容": "複合コンテンツ",
  "网络广播剧": "WEBドラマ", "网络广播节目": "WEBラジオ", "网络语音": "WEBボイス",
  "网络公开曲": "WEB公開曲", "DLsite音声": "DLsite音声", [unclassifiedCategory]: "分類未確認"
};
const categoryLabel = value => categories[value] || value;
const offerTerms = {
  "按卖家、收货地及订单金额": "送料は販売者・配送先・注文金額による",
  "按卖家、订单及收货地": "送料は販売者・配送先・注文金額による",
  "按地区、金额及卖家": "送料は販売者・配送先・注文金額による",
  "运费按收货地与订单金额": "送料は配送先・注文金額による",
  "按收货地及订单金额": "送料は配送先・注文金額による",
  "按地区及订单金额计算": "送料は配送先・注文金額による",
  "按地区与订单金额": "送料は配送先・注文金額による",
  "按分店与收货地": "送料は店舗・配送先による",
  "按商品页与收货地": "送料は商品ページ・配送先を参照",
  "按收货地及结账结果": "送料は配送先・決済画面を参照",
  "商品页确认运费": "送料は商品ページを参照", "运费见商品页": "送料は商品ページを参照",
  "本州等满 ¥5,000 包邮，其他地区按页面": "本州などは5,000円以上で送料無料。その他の地域は商品ページを参照",
  "满额包邮，另有地区或手续费条件": "送料無料・手数料の条件は商品ページを参照",
  "包邮地区见页面": "送料無料の対象地域は商品ページを参照",
  "BOOTH 仓库配送，运费另计": "BOOTH倉庫から発送・送料別",
  "包邮": "送料無料", "免运费": "送料無料", "运费到付": "着払い", "运费另计": "送料別", "另计": "送料別",
  "按配送方式另计": "配送方法に応じた送料が別途必要",
  "中古单碟": "中古CD単品", "二手单碟": "中古CD単品", "单碟": "CD単品",
  "单品": "単品", "中古单品": "中古単品", "同捆套装": "同梱セット", "套装": "セット",
  "中古套装": "中古セット", "套装含特典": "特典付きセット", "中古限定套装": "中古限定セット",
  "中古限定版套装": "中古限定版セット", "二手限定版套装": "中古限定版セット", "限定套装": "限定セット",
  "中古蓝光套装": "中古Blu-rayセット", "中古 Blu-ray 套装": "中古Blu-rayセット",
  "C108 同捆套装": "C108 同梱セット", "中古 USB 单品": "中古USB単品", "USB 单品": "USB単品",
  "新品实体下载卡": "新品ダウンロードカード", "二手实体下载卡": "中古ダウンロードカード",
  "中古卡牌附 CD 套装": "中古カード・CDセット", "中古 DVD 附初回 B": "中古DVD・初回特典B付き",
  "中古 DVD 附初回 C": "中古DVD・初回特典C付き", "场刊附 CD 套装": "パンフレット・CDセット",
  "未开封套装": "未開封セット", "未开封单碟": "未開封CD単品", "未开封游戏套装含双碟": "未開封ゲーム・CD2枚付きセット",
  "数字下载": "ダウンロード版", "数字发行": "デジタル配信", "数字专辑": "デジタルアルバム",
  "数字单曲或 EP": "デジタルシングル・EP", "游戏原声数字专辑": "サウンドトラック配信",
  "2013 年版": "2013年版", "豪华限定版": "豪華限定版", "后发合辑收录": "後発のコンピレーションに収録",
  "合辑收录": "コンピレーションに収録", "日本进口 2LP": "日本盤2LP", "远端仓库调货": "倉庫から取り寄せ",
  "当前出价": "現在価格", "一口价": "即決", "雅虎闲置交易": "Yahoo!フリマ",
  "澳区商品页；各区显示价格按账号地区": "豪州の商品ページ。価格はアカウントの地域設定による",
  "标准版 / Hi-Res": "通常版 / ハイレゾ", "Apple 数字下载，日本区": "Apple ダウンロード版（日本）"
};
function displayPrice(value) {
  return value?.replace("日本国内条件免运费", "日本国内は条件付きで送料無料").replace("限时，通常", "期間限定・通常価格").replaceAll("单曲", "単曲").replaceAll("合辑", "アルバム").replaceAll("，", "、");
}

function offerField(value) {
  return value?.split(" · ").map(part => offerTerms[part] || displayCaption(part).replace("日本国内条件免运费", "日本国内は条件付きで送料無料").replace(/^运费 /, "送料 ").replace(/ 至 /g, "〜")).join(" / ");
}
const captionLabels = JSON.parse($("index-captions").textContent);
const displayCaption = label => Object.hasOwn(captionLabels, label) ? captionLabels[label] : label;
const budgetLimitCny = 100;
const budgetLimitLabel = budgetLimitCny + "元";

const stateLabels = {
  archived: "整理済み", online: "入手可能な音源あり", sale: "販売中", blocked: "確認不可", complete: "全件調査済み", verify: "要確認", history: "過去の情報",
  "no-channel": "入手先を確認できず", unchecked: "未調査・記録なし", purchased: "購入済み", included: "所持品に収録", reissued: "復刻版を所持",
  "to-buy": "購入予定", unobtainable: "入手困難", retired: "収集対象外",
  "high-price": "予算超過", "non-high-price": "予算内", upgrade: "音質の改善が必要", partial: "一部所持",
  alternate: "別版を所持", unverified: "所持状況未確認", pending: "対応待ち", missing: "未所持"
};
const filterDescriptions = {
  "no-channel": "入手できる音源や販売中の商品を確認できていません。",
  unobtainable: "現在は入手が難しいため、いったん保留にした商品です。",
  retired: "今後の収集対象から外した商品です。",
  "high-price": "確認できた最安値が、人民元換算で" + budgetLimitLabel + "を超える商品です。",
  "non-high-price": "確認できた最安値が、人民元換算で" + budgetLimitLabel + "以内の商品です。",
  verify: "候補は見つかっています。版・収録内容・購入可否などの確認が必要です。",
  history: "リンク切れ、音源を探す投稿、買取情報、取引終了などの記録です。"
};
const filterGroups = [
  { id: "queue", band: "actions", label: "対応状況", mode: "single",
    filters: ["pending", "to-buy", "unobtainable", "retired"] },
  { id: "access", band: "acquisition", label: "入手先", mode: "any", filters: ["online", "sale", "no-channel"] },
  { id: "price", band: "acquisition", label: "予算（" + budgetLimitLabel + "）", mode: "single", filters: ["high-price", "non-high-price"] },
  { id: "local", band: "context", label: "所持状況", mode: "any",
    filters: ["missing", "partial", "upgrade", "purchased", "included", "reissued", "alternate", "archived", "unverified"] },
  { id: "review", band: "context", label: "調査状況", mode: "any", filters: ["complete", "verify", "blocked", "unchecked", "history"] },
  { id: "special", band: "custom", label: "その他の条件", mode: "all", filters: [] }
];
const filterModes = { single: "1つだけ", any: "いずれかに一致", all: "すべてに一致" };
const manualStates = [
  { id: "purchased", storageName: "purchased", entries: new Set() },
  { id: "not-purchased", storageName: "not-purchased", entries: new Set(), internal: true },
  { id: "to-buy", storageName: "to-buy", entries: new Set() },
  { id: "unobtainable", storageName: "unobtainable", entries: new Set() },
  { id: "retired", storageName: "retired", entries: new Set() }
];
const jpyMarkets = new Set([...markets, "BOOTH", "DLsite", "OTOTOY", "ソフマップ", "レコチョク"]);
let rates;
const specialLabels = new Map();
const priorityStates = [
  ["P1 未所持", ["missing"]],
  ["P2 要補完", ["partial", "upgrade"]],
  ["P3 入手は任意", ["purchased", "included", "reissued", "alternate"]],
  ["P4 整理済み", ["archived"]],
  [stateLabels.unverified, ["unverified"]]
];
const priority = entry => priorityStates.find(([, states]) => states.includes(ownership(entry)))?.[0];
const sourceLabels = {
  valid: "入手可能", verify: stateLabels.verify, blocked: "取得できず", expired: "リンク切れ", lead: "参考情報",
  not_found: "該当なし", unchecked: "未調査"
};
const offerLabels = {
  blocked: "確認不可",
  available: "販売中", verify: stateLabels.verify, sold: "取引終了・売り切れ",
  out_of_stock: "在庫切れ", removed: "掲載終了", buyback: "買取情報", lead: "参考情報",
  not_found: "該当なし", unchecked: "未調査", not_applicable: "旧記録・調査省略"
};
const foldedStatuses = new Set(["not_found", "unchecked", "not_applicable"]);
const splitView = matchMedia("(min-width: 1000px) and (min-height: 540px)");
const releases = [];
let visibleReleases = [];
let selectedRelease = null;
let copiedLinks = [];
let sourceReviewDeferred = false;
let combinedView = false;
let toastTimer;
// Historical notes remain searchable and copyable without changing the source JSON.
function researchNote(value, css = "note") {
  const text = displayCaption(value);
  const simplified = /[这为从进认图盘见经无现过备买价档张联资应检线该发仅请报载删实专别网获还铺页结询类况链时场转给标证卖译费书录齐详优换补购广识临规级库单]/u;
  if (!simplified.test(text)) {
    return element("p", text, css);
  }
  const node = element("div", "", css);
  const facts = new Set(text.match(/HTTP ?\d{3}|\d+(?:\.\d+)? ?(?:MiB|GiB|MB|GB|KFB)|\b(?:WAV|FLAC|MP3|CUE|LOG|RAR|ZIP)\b/gi));
  if (facts.size) node.append([...facts].join("・") + " ");
  const original = element("details");
  const quote = element("blockquote", value);
  quote.lang = "zh-CN";
  original.append(element("summary", "調査記録の原文を表示（中国語）"), quote,
    copyButton("原文をコピー", value));
  node.append(original);
  return node;
}

function element(tag, value, css) {
  const node = document.createElement(tag);
  if (value) node.textContent = value;
  if (css) node.className = css;
  return node;
}

function badge(value, css) {
  return element("span", value, "badge " + css);
}

function webUrl(url) {
  try {
    const safe = new URL(url);
    return safe.protocol === "https:" || safe.protocol === "http:" ? safe.href : null;
  } catch { return null; }
}

function webLink(url, label) {
  const href = webUrl(url);
  if (!href) return null;
  const anchor = element("a", label);
  anchor.href = href;
  anchor.target = "_blank";
  anchor.rel = "noreferrer noopener";
  return anchor;
}

function relativeUrl(path) {
  const clean = path.replaceAll("\\", "/");
  if (clean.startsWith("/") || clean.includes(":") || clean.split("/").includes("..")) return null;
  return clean.split("/").map(encodeURIComponent).join("/");
}

function shareUrl(url, code) {
  if (!url || !code) return url;
  try {
    const value = new URL(url);
    if (["pan.baidu.com", "yun.baidu.com"].includes(value.hostname)) {
      value.searchParams.set("pwd", code);
      return value.href;
    }
  } catch { return url; }
  return url;
}

function notify(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 2200);
}

async function copy(value) {
  if (navigator.clipboard) {
    try {
      await navigator.clipboard.writeText(value);
      notify("コピーしました");
      return;
    } catch { /* Local files can require the legacy fallback. */ }
  }
  const active = document.activeElement;
  const field = element("textarea");
  field.value = value;
  field.style.cssText = "position:fixed;top:0;left:0;opacity:0";
  document.body.append(field);
  field.select();
  let copied;
  try { copied = document.execCommand("copy"); } catch { copied = false; }
  field.remove();
  active?.focus({ preventScroll: true });
  if (copied) {
    notify("コピーしました");
  } else {
    $("manual-text").value = value;
    if (!$("manual").open) $("manual").showModal();
    $("manual-text").select();
  }
}

function copyButton(label, value) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", () => copy(value));
  return button;
}

function channel(name, entries, price, owner) {
  const section = element("div", "", "channel");
  section.dataset.seller = name;
  section.append(element("h3", displayMarket(name)));
  for (const entry of entries) {
    const result = element("div", "", "channel-entry");
    const line = element("div", "", "line");
    const status = (entry.refreshCheck?.confirmed === false ? "前回 " : "") + (price ? offerLabels : sourceLabels)[entry.status];
    line.append(badge(status, entry.status));
    const url = price ? entry.url : shareUrl(entry.url, entry.extractionCode);
    const link = url && webLink(url, displayCaption(entry.label) || (price ? "商品ページ" : "配布・共有ページ"));
    const post = entry.postUrl && webLink(entry.postUrl, "投稿");
    if (link) line.append(link);
    if (post) line.append(post);
    if (entry.checkedAt) line.append(element("time", entry.checkedAt, "meta"));
    result.append(line);
    const fields = element("div", "", "listing-fields");
    for (const [label, value] of [["価格", displayPrice(entry.price)], ["送料", offerField(entry.shipping)], ["販売形態", offerField(entry.saleType)],
        ["形式", offerField(entry.formats)], ["地域", offerField(entry.region)], ["ファイル名", entry.fileName],
        ["容量", entry.size], ["確認範囲", entry.verifiedThrough], ["消費KFB", entry.kfb == null ? null : String(entry.kfb)], ["共有コード", entry.extractionCode], ["解凍パスワード", entry.archivePassword]]) {
      if (!value) continue;
      const pair = element("span");
      pair.append(element("small", label), element("strong", value));
      fields.append(pair);
    }
    if (fields.childElementCount) result.append(fields);
    const actions = element("div", "", "actions");
    if (link) actions.append(copyButton(price ? "商品リンクをコピー" : "リンクをコピー", link.href));
    if (post) actions.append(copyButton("投稿リンクをコピー", post.href));
    if (price && owner && entry.url && refreshable(owner, entry.url)) {
      const button = element("button", "この商品の販売状況を確認");
      button.type = "button";
      button.addEventListener("click", () => openOfferPanel(owner, entry.url));
      actions.append(button);
    }
    if (entry.extractionCode) {
      actions.append(copyButton("共有コードをコピー", entry.extractionCode));
      if (link) actions.append(copyButton("リンクと共有コードをコピー", link.href + "\n共有コード " + entry.extractionCode));
    }
    if (entry.archivePassword) actions.append(copyButton("解凍パスワードをコピー", entry.archivePassword));
    if (actions.childElementCount) result.append(actions);
    if (entry.refreshCheck) {
      const last = entry.refreshCheck;
      const limited = last.accessLimited ?? /HTTP (?:401|403|429)\b/.test(last.note);
      const status = last.confirmed ? "確認済み" : limited ? "アクセス制限" : "確認できず";
      const timestamp = last.attemptedAt?.slice(0, 16).replace("T", " ");
      const label = timestamp ? status + "（" + timestamp + "）" : status;
      result.append(element("p", [label, last.note].filter(Boolean).join(" "),
        "note refresh-note" + (last.confirmed ? "" : " status-stale")));
    }
    if (entry.note && entry.note !== entry.refreshCheck?.note) {
      const date = entry.refreshCheck?.originalCheckedAt;
      if (date) result.append(element("small", "前回までの調査（" + date + "）"));
      result.append(researchNote(entry.note));
    }
    section.append(result);
  }
  return section;
}

function channelRows(records, name, inScope, recheckSkipped) {
  const rows = (records?.[name] || []).filter(row =>
    inScope ? !recheckSkipped || row.status !== "not_applicable" : row.status !== "unchecked");
  return inScope && !rows.length ? [{ status: "unchecked" }] : rows;
}

function lookupSection(title, names, records, { price = false, reviewChannels = names, recheckSkipped = false, owner } = {}) {
  const section = element("section");
  section.append(element("h2", title));
  const confirmed = [];
  const toVerify = [];
  const leads = [];
  const folded = [];
  const confirmedStatus = price ? "available" : "valid";
  for (const name of new Set([...names, ...reviewChannels])) {
    const results = channelRows(records, name, reviewChannels.includes(name), recheckSkipped);
    const usable = results.filter(result => price ? hasStock(result) : result.status === confirmedStatus);
    const pending = results.filter(result => result.status === "verify" || (price && result.status === "available" && !hasStock(result)));
    const other = results.filter(result => foldedStatuses.has(result.status));
    const clues = results.filter(result => result.status !== confirmedStatus &&
      result.status !== "verify" && !foldedStatuses.has(result.status));
    if (usable.length) confirmed.push(channel(name, usable, price, owner));
    if (pending.length) toVerify.push(channel(name, pending, price, owner));
    if (clues.length) leads.push(channel(name, clues, price, owner));
    if (other.length) folded.push(channel(name, other, price, owner));
  }
  section.append(...confirmed, ...toVerify, ...leads);
  if (folded.length) {
    const details = element("details", "", "other-results");
    details.append(element("summary", `その他の調査結果（${folded.length}件）`), ...folded);
    section.append(details);
  }
  return section;
}

function showArt(images) {
  const gallery = element("div", "", "gallery");
  for (const art of images) {
    const imageUrl = relativeUrl(art.path);
    if (!imageUrl) continue;
    const figure = element("figure");
    const zoom = element("a");
    zoom.href = imageUrl;
    zoom.target = "_blank";
    const image = element("img");
    image.width = 106;
    image.height = 106;
    image.src = imageUrl;
    image.alt = displayCaption(art.label);
    image.loading = "lazy";
    zoom.append(image);
    const caption = element("figcaption", displayCaption(art.label));
    const source = art.sourceUrl && webLink(art.sourceUrl, "画像の出典");
    if (source) caption.append(" · ", source);
    figure.append(zoom, caption);
    gallery.append(figure);
  }
  return gallery;
}

function ownedAudioSection(entry) {
  if (!["included", "reissued", "alternate"].includes(entry.localState) && !entry.ownedAudio?.length) return null;
  const section = element("section");
  section.append(element("h2", entry.localState === "included" ? "収録先の音声" : "所持している対応版"));
  const matchLabels = {full: "全編一致", partial: "一部一致", different: "別編集・別録音", unknown: "未確認"};
  if (entry.audioMatch) section.append(element("p", "音声の一致範囲　" + matchLabels[entry.audioMatch], "note"));
  const versions = entry.ownedAudio || [];
  for (const audio of versions) {
    const item = element("div", "", "owned-audio");
    item.append(element("h3", audio.title));
    for (const [label, value] of [["収録内容", audio.contents], ["形式", audio.format], ["保存先", audio.localPath]]) {
      if (!value) continue;
      const field = element("p", "", "note");
      field.append(label + " ", label === "保存先" ? element("code", value) : document.createTextNode(value));
      item.append(field);
    }
    if (audio.localPath) {
      const actions = element("div", "", "actions");
      actions.append(copyButton("収録先のパスをコピー", audio.localPath));
      item.append(actions);
    }
    if (audio.reference) {
      const link = webLink(audio.reference, "収録内容の出典");
      if (link) {
        const note = element("p", "", "note");
        note.append(link);
        item.append(note);
      }
    }
    item.append(audio.artwork?.length ? showArt(audio.artwork) :
      researchNote(audio.artNote || "対応版の画像は未確認です。", "note"));
    section.append(item);
  }
  if (!versions.length) {
    section.append(researchNote(entry.ownedAudioNote || "対応する音声の保存先と画像は未確認です。", "note"));
  }
  return section;
}

function quoteCurrency(channel, offer) {
  if (jpyMarkets.has(displayMarket(channel)) || (channel === "iTunes Store" && offer.url?.startsWith("https://music.apple.com/jp/"))) return "JPY";
}

function money(text, fallback) {
  const match = text?.normalize("NFKC").trim().match(
    /^(?:([A-Z]{3}|A\$|AU\$|US\$|HK\$|CA\$|S\$|JP¥|CN¥|¥|€|£|人民币)\s*)?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(元|円)?$/i
  );
  if (!match) return null;
  const [, prefix, value, suffix] = match;
  const codes = {
    "¥": fallback, "JP¥": "JPY", "CN¥": "CNY", "人民币": "CNY", "€": "EUR", "£": "GBP",
    "A$": "AUD", "AU$": "AUD", "US$": "USD", "HK$": "HKD", "CA$": "CAD", "S$": "SGD"
  };
  const suffixCurrency = suffix === "元" ? "CNY" : suffix === "円" ? "JPY" : undefined;
  const explicit = prefix && (Object.hasOwn(codes, prefix.toUpperCase()) ? codes[prefix.toUpperCase()] : prefix.toUpperCase());
  if (explicit && suffixCurrency && prefix !== "¥" && explicit !== suffixCurrency) return null;
  const currency = suffixCurrency || explicit || fallback;
  const amount = Number(value.replaceAll(",", ""));
  return currency && Number.isFinite(amount) ? { amount, currency } : null;
}

function lowestPurchasePrice(entry, shop) {
  let best = null;
  for (const [list, digital] of [[entry.offers, false], [entry.digitalOffers, true]]) {
    for (const [store, offers] of Object.entries(list || {})) {
      for (const offer of offers) {
        if (shop && siteName(store, offer) !== shop) continue;
        if (!hasStock(offer) || /当前出价|現在価格|入札中/.test(offer.saleType)) continue;
        const price = offer.priceForTarget || money(
          offer.price?.normalize("NFKC").replace(/\s*\(限时[^)]*\)$/, ""), quoteCurrency(store, offer)
        );
        if (!price || !rates.cnyPerUnit[price.currency]) continue;
        const shippingText = offer.shipping?.trim() || "";
        const freeShipping = digital || /^(包邮|免运费|送料無料|送料込み)$/.test(shippingText);
        const shipping = !freeShipping && money(shippingText.replace(/^(运费|送料)\s*/, ""), price.currency);
        const shippingRate = shipping && rates.cnyPerUnit[shipping.currency];
        const cny = price.amount * rates.cnyPerUnit[price.currency] + (shippingRate ? shipping.amount * shippingRate : 0);
        if (!best || cny < best.cny) {
          const freight = digital ? "ダウンロード" : freeShipping ? "送料無料" : shippingRate ? "送料込み" : "送料未確定";
          best = { cny, store: siteName(store, offer), freight };
        }
      }
    }
  }
  return best;
}

function isSourceReviewDeferred(entry) {
  return sourceReviewDeferred && entry.sourceReviewActive !== true;
}

const manualMark = entry => manualStates.findLast(state => state.entries.has(entry.id));
function ownership(entry) {
  if (entry.localState === "archived") return "archived";
  const mark = manualMark(entry)?.id;
  if (mark === "purchased") return "purchased";
  if (entry.localState === "purchased" && mark) return "missing";
  return entry.localState;
}

function flags({ entry, purchasePrice, sites, shops }) {
  const local = ownership(entry);
  const special = entry.statusFilterIds || [];
  const sources = Object.values(entry.sources || {}).flat();
  const sales = [...Object.values(entry.offers || {}), ...Object.values(entry.digitalOffers || {})].flat();
  const online = sources.some(row => row.status === "valid");
  const result = new Set([local, ...special]);
  if (local === "purchased" && ["included", "reissued", "alternate", "partial", "upgrade"].includes(entry.localState)) {
    result.add(entry.localState);
  }
  const mark = manualMark(entry);
  if (local !== "archived" && mark && !mark.internal) result.add(mark.id);
  else if (["missing", "partial", "upgrade"].includes(local)) result.add("pending");
  if (online) result.add("online");
  if (shops.length) result.add("sale");
  const incomplete = sites.filter(site => !site.done);
  if (sites.length && !incomplete.length) result.add("complete");
  for (const site of incomplete) result.add(site.state);
  if (!online && !shops.length && sites.some(site => /^(sources|offers|digitalOffers)\//.test(site.key)) &&
      !incomplete.some(site => /^(sources|offers|digitalOffers)\//.test(site.key))) result.add("no-channel");
  if (purchasePrice) result.add(purchasePrice.cny > budgetLimitCny ? "high-price" : "non-high-price");
  if (sources.some(row => ["expired", "lead"].includes(row.status)) ||
      sales.some(row => ["sold","out_of_stock","removed","buyback","lead"].includes(row.status))) result.add("history");
  return [...result];
}

function updateReleaseBadges(info) {
  const { entry, chips } = info;
  info.states = flags(info);
  chips.replaceChildren(badge(priority(entry), "priority " + ownership(entry)));
  if (combinedView) chips.append(element("span", entry.company, "meta company-name"));
  for (const status of info.states.filter(value => !["pending", "missing", "archived", "unverified", "history", "unchecked", "sale"].includes(value))) {
    const special = specialLabels.has(status);
    chips.append(badge(special ? specialLabels.get(status) : stateLabels[status], special ? entry.localState : status));
  }
  if (info.shops.length) {
    const selectedShop = $("shop").value;
    const sellers = selectedShop && info.shops.includes(selectedShop) ? selectedShop : info.shops.join("・");
    const cost = info.purchasePrice ? "　約" + info.purchasePrice.cny.toFixed(2) + "元" : "";
    chips.append(element("span", sellers + cost, "sellers"));
  }
  if (info.sites.length) chips.append(element("span", "調査 " + (info.sites.length - info.gaps) + "/" + info.sites.length, "ratio"));
  for (const state of manualStates) {
    const button = info.markButtons?.[state.id];
    if (!button) continue;
    const marked = info.states.includes(state.id);
    const label = stateLabels[state.id];
    button.title = marked ? `「${label}」を解除` : `「${label}」に設定`;
    button.setAttribute("aria-pressed", String(marked));
  }
}

function toggleMark(info, state, button) {
  const { entry } = info;
  const restoreFocus = document.activeElement === button;
  const marked = !info.states.includes(state.id);
  const next = marked ? state : (entry.localState === "purchased" && state.id === "purchased" ?
    manualStates.find(other => other.internal) : undefined);
  let saved = true;
  try {
    if (next) localStorage.setItem(next.keyPrefix + entry.id, "1");
    for (const other of manualStates) {
      if (other !== next) localStorage.removeItem(other.keyPrefix + entry.id);
    }
  } catch {
    saved = false;
  }
  for (const other of manualStates) {
    if (other === next) other.entries.add(entry.id);
    else other.entries.delete(entry.id);
  }
  updateReleaseBadges(info);
  refresh();
  if (restoreFocus && (info.article.hidden || !button.isConnected)) {
    const nextControl = visibleReleases.includes(selectedRelease) ? selectedRelease.control : null;
    (nextControl ?? $("query")).focus();
  }
  notify(saved ? (next && !next.internal ? `「${stateLabels[next.id]}」に設定しました` : "設定を解除しました") : "ブラウザーに保存できません。このページを開いている間だけ設定が有効です");
}

function releaseData(entry) {
  const validLinks = Object.values(entry.sources || {}).flatMap(rows => rows
    .filter(source => source.status === "valid")
    .map(source => webUrl(shareUrl(source.url, source.extractionCode))).filter(Boolean));
  const groups = reviewGroups(entry);
  const sites = groups.flatMap(group => group.sites);
  const shops = [...new Set(groups.filter(g => g.offers).flatMap(g => Object.keys(g.records).filter(n => g.records[n].some(hasStock))))];
  return { validLinks, purchasePrice: lowestPurchasePrice(entry, $("shop").value),
    sites, groups, shops, gaps: sites.filter(s => !s.done).length,
    search: searchText([entry.company, entry.title, entry.catalog, entry.work, categoryLabel(entry.category),
      entry.note, entry.filename, entry.localPath, entry.localEvidence, entry.edition, entry.medium, entry.bonusStore, entry.contents, ...shops,
      ...groups.flatMap(g => Object.entries(g.records).flatMap(([k, rows]) => [k, ...rows.flatMap(r => [r.label, r.query, r.note, r.remaining, r.formats, r.fileName, r.url])])),
      ...Object.keys(entry.offers || {}), ...Object.keys(entry.sources || {}), ...(entry.ownedAudio || []).map(a => a.title)].join(" ")) };
}

function release(entry) {
  const article = element("article", "", "release");
  article.id = "release-" + entry.id;
  const row = element("div", "", "row");
  const control = element("button", "", "release-control");
  control.type = "button";
  control.setAttribute("aria-label", entry.title);
  const cover = entry.artwork?.find(art => art.kind === "Cover") || entry.artwork?.[0];
  const coverUrl = cover && relativeUrl(cover.path);
  if (!coverUrl) control.append(element("span", "♪", "thumb blank"));
  if (coverUrl) {
    const image = element("img", "", "thumb");
    image.width = 26;
    image.height = 32;
    image.src = coverUrl;
    image.alt = "";
    image.loading = "lazy";
    control.append(image);
  }
  const title = element("span", "", "title");
  title.lang = "ja";
  title.append(entry.localState === "archived" ? element("del", entry.title) : document.createTextNode(entry.title));
  const chips = element("div", "", "chips");
  control.append(title, chips);
  const copyTitle = copyButton("商品名をコピー", entry.title);
  copyTitle.classList.add("copy-title");
  row.append(control, copyTitle);
  const inline = element("div");
  inline.id = "details-" + entry.id;
  inline.hidden = true;
  article.append(row, inline);
  const info = { article, control, inline, entry, chips, open: false, ...releaseData(entry) };
  updateReleaseBadges(info);
  control.addEventListener("click", () => {
    if (splitView.matches) selectRelease(info);
    else {
      setExpanded(info, !info.open);
      if (info.open) selectedRelease = info;
      updateExpand();
    }
  });
  control.addEventListener("keydown", event => {
    if (!splitView.matches) return;
    const index = visibleReleases.indexOf(info);
    const keys = { ArrowUp: index - 1, ArrowDown: index + 1, Home: 0, End: visibleReleases.length - 1 };
    if (!Object.hasOwn(keys, event.key)) return;
    event.preventDefault();
    const next = visibleReleases[keys[event.key]];
    if (next) {
      selectRelease(next);
      next.control.focus({ preventScroll: true });
      next.control.scrollIntoView({ block: "nearest" });
    }
  });
  return info;
}

function releaseDetail(releaseInfo) {
  const { entry, groups } = releaseInfo;
  const body = element("div", "", "detail");
  const heading = element("div", "", "detail-heading");
  const cover = entry.artwork?.find(a => a.kind === "Cover") || entry.artwork?.[0];
  if (cover && relativeUrl(cover.path)) {
    const link = element("a", "", "jacket");
    link.href = relativeUrl(cover.path);
    link.target = "_blank";
    const art = element("img");
    art.src = link.href;
    art.alt = displayCaption(cover.label);
    link.append(art);
    heading.append(link);
  }
  const title = element("h2", entry.title);
  title.lang = "ja";
  const headingInfo = element("div", "", "heading-info");
  headingInfo.append(element("p", [entry.company, categoryLabel(entry.category), entry.catalog].filter(Boolean).join("　"), "meta"), title);
  heading.append(headingInfo, copyButton("商品名をコピー", entry.title));
  const lookup = element("div", "", "lookup");
  const workItems = releases.filter(info => info.entry.company === entry.company && info.entry.work === entry.work
    && refreshable(info));
  if (workItems.length) {
    const actions = element("div", "", "actions work-tools");
    const button = element("button", "作品の販売状況を確認");
    button.type = "button";
    button.addEventListener("click", () => openOfferPanel(releaseInfo, null, "work"));
    actions.append(button);
    lookup.append(actions);
  }
  for (const group of groups.filter(g => !g.info)) {
    const names = [...new Set([...group.names, ...Object.keys(group.records)])];
    if (!names.length) continue;
    if ($("shop").value && group.offers) names.sort((a, b) => Number(b === $("shop").value) - Number(a === $("shop").value));
    const label = {sources: "音源の入手先", offers: "店舗・中古出品", digitalOffers: "正規ダウンロード販売"}[group.kind];
    const ratio = group.sites.length ? group.complete + " / " + group.sites.length + " 調査済み" :
      group.deferred ? "調査保留・過去の記録" : "対象外・過去の記録";
    const section = lookupSection(label, names, group.records, {
      price: group.offers, reviewChannels: group.names, recheckSkipped: true, owner: releaseInfo
    });
    section.firstChild.append(element("span", ratio, "section-count"));
    if ($("shop").value && group.offers && group.records[$("shop").value]?.some(hasStock)) {
      section.classList.add("shop-match");
      lookup.prepend(section);
    } else lookup.append(section);
  }
  if (!lookup.childElementCount) lookup.append(element("p", "入手先の調査は対象外です。", "note"));
  if (workItems.length) lookup.append(lookup.querySelector(".work-tools"));
  const estimate = releaseInfo.purchasePrice;
  if (estimate && entry.localState !== "archived") {
    const text = `確認できた最安値は約${estimate.cny.toFixed(2)}元（人民元／${displayMarket(estimate.store)}・${estimate.freight}）`;
    const summary = element("p", text + " ", "note");
    summary.append(webLink(rates.sourceUrl, `換算レート（${rates.checkedAt}）`));
    lookup.prepend(summary);
  }

  const reference = element("div");
  const info = element("section");
  info.append(element("h2", "商品情報・保存先"));
  const actions = element("div", "", "actions");
  for (const [label, value] of [["メーカー", combinedView && entry.company], ["作品名", entry.work], ["品番", entry.catalog], ["ファイル名", entry.filename], ["保存先", entry.localPath]]) {
    if (!value) continue;
    const paragraph = element("p", "", "note");
    paragraph.classList.add("fact");
    paragraph.append(element("span", label), element("code", value));
    info.append(paragraph);
    actions.append(copyButton(label + "をコピー", value));
  }
  if (actions.childElementCount) info.append(actions);
  for (const [label, text] of [["分類", categoryLabel(entry.category)], ["発売日", entry.releaseDate],
      ["対象版", entry.edition], ["媒体", entry.medium], ["特典元", entry.bonusStore], ["収録内容", entry.contents],
      ["所持形式", displayCaption(entry.localFormat)], ["希望形式", displayCaption(entry.targetFormat)], ["所持記録", entry.localEvidence], ["調査メモ", entry.note]]) {
    if (text) {
      const p = element("div", "", "note fact");
      p.append(element("span", label), researchNote(text));
      info.append(p);
    }
  }
  for (const source of entry.references || []) {
    const link = webLink(source.url, displayCaption(source.label) || "発売情報");
    if (link) {
      const item = element("p", "", "note");
      item.append(link);
      info.append(item);
    }
  }
  const imageSection = element("section");
  const ownedAudio = ownedAudioSection(entry);
  imageSection.append(element("h2", ownedAudio ? "対象商品のジャケット・ブックレット・盤面" : "ジャケット・ブックレット・盤面"));
  if (entry.artwork?.length) imageSection.append(showArt(entry.artwork));
  if (entry.artNote || !entry.artwork?.length) imageSection.append(researchNote(entry.artNote || "同じ版の画像は未確認です。", "note"));
  for (const [key, label] of Object.entries({Cover:"表紙", Back:"裏面", Disc:"盤面", Obi:"帯", BK:"冊子"})) {
    const text = entry.artChecks?.[key];
    if (text) {
      const row = element("div", "", "note fact");
      row.append(element("span", label), researchNote(text));
      imageSection.append(row);
    }
  }
  if (entry.localState !== "archived") {
    const mark = element("div", "", "actions mark-action");
    mark.setAttribute("role", "group");
    mark.setAttribute("aria-label", "収集状況の設定");
    mark.append(element("span", "収集状況の設定", "meta"));
    releaseInfo.markButtons = {};
    for (const state of manualStates.filter(state => !state.internal)) {
      const button = element("button", stateLabels[state.id], "mark-toggle " + state.id);
      button.type = "button";
      button.addEventListener("click", () => toggleMark(releaseInfo, state, button));
      releaseInfo.markButtons[state.id] = button;
      mark.append(button);
    }
    updateReleaseBadges(releaseInfo);
    heading.append(mark);
  }
  if (ownedAudio) reference.append(ownedAudio);
  reference.append(info, imageSection);
  const nav = element("div", "", "detail-nav");
  const total = releaseInfo.sites.length;
  const count = total ? " " + (total - releaseInfo.gaps) + "/" + total : "";
  const panes = [["入手先・販売", lookup], ["商品・画像", reference], ["調査記録" + count, reviewSummary(releaseInfo)]];
  const target = activeDetail;
  const choose = selected => {
    if (selected === 2) {
      const coverage = panes[2][1];
      for (const item of coverage.querySelectorAll("[data-site]")) {
        const match = item.dataset.site === $("site").value;
        item.classList.toggle("active-site", match);
        if (match) item.open = true;
        item.closest(".coverage-row").classList.toggle("active-group", $("site").value.startsWith(item.dataset.site.split("/")[0] + "/"));
      }
    }
    panes.forEach(([, pane], i) => {
      pane.hidden = i !== selected;
      nav.children[i].setAttribute("aria-pressed", String(i === selected));
    });
  };
  for (const [i, [label, pane]] of panes.entries()) {
    pane.id = "pane-" + i + "-" + entry.id;
    const button = element("button", label);
    button.setAttribute("aria-controls", pane.id);
    button.addEventListener("click", () => { activeDetail = i; choose(i); });
    nav.append(button);
  }
  releaseInfo.choose = choose;
  choose(target);
  body.append(heading, nav, ...panes.map(([, panel]) => panel));
  return body;
}

function mountDetail(info, target) {
  info.body ??= releaseDetail(info);
  if (info.body.parentElement !== target) target.replaceChildren(info.body);
}

function setExpanded(info, open) {
  info.open = open;
  info.inline.hidden = !open;
  info.control.setAttribute("aria-expanded", String(open));
  if (open) { mountDetail(info, info.inline); info.choose(activeDetail); }
}

function selectRelease(info) {
  const pane = $("detail-pane");
  if (selectedRelease) {
    selectedRelease.control.removeAttribute("aria-current");
    selectedRelease.control.tabIndex = -1;
  }
  selectedRelease = info;
  if (info) {
    info.control.setAttribute("aria-current", "true");
    info.control.tabIndex = 0;
    if (info.body?.parentElement !== pane) {
      mountDetail(info, pane);
      info.choose(activeDetail);
      pane.scrollTop = 0;
    }
    pane.tabIndex = 0;
  } else {
    pane.replaceChildren();
    pane.removeAttribute("tabindex");
  }
}

function updateLayout() {
  const split = splitView.matches;
  document.documentElement.classList.toggle("split-view", split);
  if (!split && selectedRelease && visibleReleases.includes(selectedRelease)) selectedRelease.open = true;
  for (const info of releases) {
    const { control, inline } = info;
    control.setAttribute("aria-controls", split ? "detail-pane" : inline.id);
    control.tabIndex = split ? -1 : 0;
    inline.hidden = split || !info.open;
    if (split) {
      control.removeAttribute("aria-expanded");
    } else {
      control.removeAttribute("aria-current");
      control.setAttribute("aria-expanded", String(info.open));
      if (info.open) mountDetail(info, inline);
    }
  }
  if (split) selectRelease(visibleReleases.includes(selectedRelease) ? selectedRelease : visibleReleases[0]);
  else {
    $("detail-pane").replaceChildren();
    $("detail-pane").removeAttribute("tabindex");
  }
  updateExpand();
}

function matchesGroup(info, group) {
  if (!group.selected.size) return true;
  const selected = [...group.selected];
  const hasState = filter => info.states.includes(filter);
  return group.mode === "all" ? selected.every(hasState) : selected.some(hasState);
}

let activeDetail = 0;
let filterShop = "";
const collator = new Intl.Collator("ja", { numeric: true });
function dateOrder(entry) {
  const iso = entry.releaseDate?.replaceAll("-", "");
  if (/^\d{8}$/.test(iso)) return Number(iso);
  const key = entry.title.match(/^\[(\d{6})\]/)?.[1];
  return key ? Number((Number(key.slice(0, 2)) >= 80 ? "19" : "20") + key) : 0;
}
function sortReleases(order) {
  const ordered = [...releases].sort((a,b) => {
    const x = a.entry, y = b.entry;
    let diff = 0;
    if (order === "price") diff = (a.purchasePrice?.cny ?? Infinity) - (b.purchasePrice?.cny ?? Infinity);
    if (order === "gaps") diff = b.gaps - a.gaps;
    if (order === "old" || order === "new") {
      const dx = dateOrder(x), dy = dateOrder(y);
      diff = dx && dy ? (dx - dy) * (order === "old" ? 1 : -1) : dy - dx;
    }
    return diff || rank(x) - rank(y) || (combinedView && collator.compare(x.company, y.company)) || collator.compare(x.title, y.title);
  });
  if (ordered.some((item,i) => item !== releases[i])) {
    releases.splice(0, releases.length, ...ordered);
    const focus = document.activeElement;
    $("entries").replaceChildren(...ordered.map(item => item.article));
    if (focus?.isConnected && document.activeElement !== focus) focus.focus({preventScroll: true});
  }
}
function refresh(event) {
  const query = searchText($("query").value.trim()).split(/\s+/);
  const shop = $("shop").value;
  const site = $("site").value;
  const siteState = $("site-state").value;
  const shopChanged = filterShop !== shop;
  if (shopChanged) {
    filterShop = shop;
    activeDetail = 0;
    for (const item of releases) {
      item.purchasePrice = lowestPurchasePrice(item.entry, shop);
      if (item.body) {
        item.body.remove();
        item.body = item.markButtons = item.choose = null;
      }
      updateReleaseBadges(item);
    }
  }
  if (["site", "site-state"].includes(event?.target?.id)) activeDetail = site || siteState ? 2 : 0;
  sortReleases($("sort").value);
  const company = $("company").value;
  const work = $("work").value;
  const category = $("category").value;
  const selectedPriority = $("priority").value;
  const base = releases.filter(info => {
    const { entry, search } = info;
    return query.every(term => search.includes(term)) && inSiteScope(info, site, siteState) &&
      (!company || company === entry.company) && (!work || work === entry.work) && (!category || category === entry.category) &&
      (!selectedPriority || selectedPriority === priority(entry));
  });
  const matchingFields = base.filter(info => !shop || info.shops.includes(shop));
  for (const option of $("priority").options) {
    option.hidden = Boolean(option.value && option.value !== selectedPriority && !releases.some(info => priority(info.entry) === option.value));
  }
  visibleReleases = matchingFields.filter(info => filterGroups.every(group => matchesGroup(info, group)));
  const visibleSet = new Set(visibleReleases);
  for (const info of releases) info.article.hidden = !visibleSet.has(info);
  updateFilterButtons(matchingFields);
  const extra = ["priority", "site", "site-state"].filter(id => $(id).value).length +
    filterGroups.reduce((n,g) => n + g.selected.size, 0);
  $("filter-toggle").textContent = extra ? "絞り込み（" + extra + "）" : "絞り込み";
  $("count").textContent = visibleReleases.length + " / " + releases.length + " 件";
  $("empty").hidden = visibleReleases.length > 0;
  copiedLinks = [...new Set(visibleReleases.flatMap(info => info.validLinks))];
  $("copy-visible").disabled = !copiedLinks.length;
  $("audit-open").disabled = !visibleReleases.length;
  updateOfferButton();
  if (splitView.matches && (!visibleReleases.includes(selectedRelease) || event?.target?.id === "sort")) {
    $("entries-view").scrollTop = 0;
    selectRelease(visibleReleases[0]);
  } else if (splitView.matches && selectedRelease) {
    if (shopChanged) selectRelease(selectedRelease);
    if (["site", "site-state"].includes(event?.target?.id)) {
      selectedRelease.choose(activeDetail);
      $("detail-pane").scrollTop = 0;
    }
    const item = selectedRelease.article.getBoundingClientRect(), list = $("entries-view").getBoundingClientRect();
    if (item.top < list.top || item.bottom > list.bottom) selectedRelease.article.scrollIntoView({ block: "nearest" });
  } else if (!splitView.matches && (shopChanged || ["site", "site-state"].includes(event?.target?.id))) {
    for (const item of releases) if (item.open) setExpanded(item, true);
  }
  updateExpand();
}

function updateExpand() {
  const allOpen = visibleReleases.length > 0 && visibleReleases.every(info => info.open);
  $("expand").textContent = allOpen ? "詳細をすべて閉じる" : "詳細をすべて開く";
  $("expand").disabled = visibleReleases.length === 0;
  return allOpen;
}

function selectValues(id, values, label = value => value) {
  for (const value of [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, "ja"))) {
    const option = element("option", label(value));
    option.value = value;
    $(id).append(option);
  }
}

function clearStateFilters() {
  for (const group of filterGroups) group.selected.clear();
  refresh();
}

function setFilter(group, filter) {
  if (!group.selected.delete(filter)) {
    if (group.mode === "single") group.selected.clear();
    group.selected.add(filter);
  }
  refresh();
}

function updateShopChoices() {
  const selected = $("shop").value;
  $("shop").replaceChildren($("shop").options[0]);
  const totals = new Map();
  for (const item of releases) for (const name of item.shops) totals.set(name, (totals.get(name) || 0) + 1);
  if (selected && !totals.has(selected)) totals.set(selected, 0);
  selectValues("shop", [...totals.keys()], name => name + "（" + totals.get(name) + "）");
  $("shop").value = selected;
}

function updateWorkOptions() {
  const select = $("work");
  select.replaceChildren(select.options[0]);
  const company = $("company").value;
  selectValues("work", releases.filter(({entry}) => !company || entry.company === company).map(({entry}) => entry.work));
}

const rank = entry => priorityStates.findIndex(([, values]) => values.includes(ownership(entry)));

function createFilterButtons() {
  const specialTones = new Map();
  const specialByPriority = priorityStates.map(() => []);
  for (const filter of specialLabels.keys()) {
    const firstMatch = releases.find(info => info.states.includes(filter));
    if (firstMatch) {
      specialByPriority[rank(firstMatch.entry)].push(filter);
      specialTones.set(filter, firstMatch.entry.localState);
    }
  }
  for (const group of filterGroups) {
    if (group.id === "special") group.filters = specialByPriority.flat();
    const panel = element("div", "", "filter-group");
    panel.dataset.group = group.id;
    const heading = element("div", "", "filter-group-heading");
    const label = element("span", group.label);
    const mode = element("span", filterModes[group.mode], "meta filter-hint");
    label.id = `filter-heading-${group.id}`;
    mode.id = `filter-mode-${group.id}`;
    heading.append(label);
    if (group.filters.length > 1 || group.id === "special") heading.append(mode);
    const options = element("div", "", "filter-options");
    options.setAttribute("role", "group");
    options.setAttribute("aria-labelledby", label.id);
    if (mode.parentElement) options.setAttribute("aria-describedby", mode.id);
    group.panel = panel;
    group.selected = new Set();
    group.buttons = new Map();
    for (const filter of group.filters) {
      const button = element("button", specialLabels.get(filter) ?? stateLabels[filter], specialTones.get(filter) ?? filter);
      button.append(element("strong"));
      button.type = "button";
      button.dataset.filter = filter;
      button.addEventListener("click", () => setFilter(group, filter));
      group.buttons.set(filter, button);
      options.append(button);
    }
    panel.append(heading, options);
    $("filter-" + group.band).append(panel);
  }
  $("all-filters").addEventListener("click", () => {
    for (const id of ["priority", "site", "site-state"]) $(id).value = "";
    activeDetail = 0;
    selectedRelease?.choose?.(0);
    clearStateFilters();
  });
}

function countStates(items) {
  const counts = new Map();
  for (const { states } of items) {
    for (const state of states) counts.set(state, (counts.get(state) ?? 0) + 1);
  }
  return counts;
}

function updateFilterButtons(matchingFields) {
  const focused = document.activeElement;
  const all = $("all-filters");
  all.setAttribute("aria-pressed", String(!["priority", "site", "site-state"].some(id => $(id).value) && filterGroups.every(group => !group.selected.size)));
  all.querySelector("strong").textContent = matchingFields.length;
  for (const group of filterGroups) {
    // Count alternatives independently in single/any groups and intersections in all groups.
    const compatible = matchingFields.filter(info => filterGroups.every(other =>
      (other === group && group.mode !== "all") || matchesGroup(info, other)));
    const counts = countStates(compatible);
    for (const [filter, button] of group.buttons) {
      const selected = group.selected.has(filter);
      const count = counts.get(filter) ?? 0;
      button.hidden = !selected && !count;
      button.disabled = !selected && count === 0;
      button.title = button.disabled ? "現在の条件では該当なし" : filterDescriptions[filter] ?? "";
      button.setAttribute("aria-pressed", String(selected));
      button.querySelector("strong").textContent = count;
    }
    group.panel.hidden = [...group.buttons.values()].every(button => button.hidden);
  }
  for (const band of $("stats").querySelectorAll("[data-filter-band]")) {
    band.hidden = !band.querySelector(".filter-group:not([hidden])");
  }
  if (focused?.matches("button[data-filter]") && (focused.disabled || focused.closest("[hidden]"))) {
    all.focus();
  }
}

const renamedIndexPattern = /^(部分整理|完全整理) 缺失音声索引$/;
const combinedIndexPattern = /^未所持の音声一覧（(部分整理|完全整理)）$/;

function manualMarkIdentity(identity) {
  return typeof identity === "string" ? identity.replace(combinedIndexPattern, "$1 缺失音声索引") : identity;
}

function markKeyPrefix(storageName, identity = indexIdentity) {
  // Keep the original storage keys for both titles of a combined index.
  identity = manualMarkIdentity(identity);
  const pathname = renamedIndexPattern.test(identity)
    ? new URL(identity + ".html", location.href).pathname
    : location.pathname;
  return `audio-index:${storageName}:${pathname}:${identity}:`;
}

function removeLegacyMarks() {
  const prefix = markKeyPrefix("skip");
  try {
    for (let index = localStorage.length - 1; index >= 0; index--) {
      const key = localStorage.key(index);
      if (key?.startsWith(prefix)) localStorage.removeItem(key);
    }
  } catch { /* Some browsers restrict storage on local pages. */ }
}

function init(data) {
  pagePlan = data.sitePlan || {};
  rates = JSON.parse($("index-rates").textContent);
  sourceReviewDeferred = data.sourceReviewDeferred === true;
  combinedView = data.combined === true;
  indexIdentity = data.title || data.company + " 音声索引";
  document.title = data.title ? indexIdentity.replace(renamedIndexPattern, "未所持の音声一覧（$1）") : data.company + "の音声一覧";
  $("heading").textContent = document.title;
  $("updated").textContent = "調査日 " + data.checkedAt;
  removeLegacyMarks();
  for (const state of manualStates) {
    state.keyPrefix = markKeyPrefix(state.storageName);
    try {
      for (const entry of data.entries) {
        const key = state.keyPrefix + entry.id;
        const from = manualMarkIdentity(entry.manualMarksFrom);
        if (from !== manualMarkIdentity(indexIdentity) && renamedIndexPattern.test(from)) {
          const previousKey = markKeyPrefix(state.storageName, from) + entry.id;
          if (localStorage.getItem(previousKey) === "1") {
            if (localStorage.getItem(key) === null) localStorage.setItem(key, "1");
            localStorage.removeItem(previousKey);
          }
        }
        if (localStorage.getItem(key) === "1") state.entries.add(entry.id);
      }
    } catch { /* Some browsers restrict storage on local pages. */ }
  }
  for (const { id, label } of data.statusFilters || []) specialLabels.set(id, label);
  const rows = document.createDocumentFragment();
  for (const entry of data.entries) {
    const info = release(entry);
    releases.push(info);
    rows.append(info.article);
  }
  $("entries").append(rows);
  $("company-filter").hidden = !combinedView;
  if (combinedView) selectValues("company", data.entries.map(entry => entry.company));
  selectValues("priority", priorityStates.map(([name]) => name));
  updateShopChoices();
  for (const [kind, label] of Object.entries(reviewLabels)) {
    const options = element("optgroup");
    options.label = label;
    const names = new Set(releases.flatMap(r => r.groups.find(g => g.kind === kind).names));
    for (const name of names) options.append(new Option(label + " / " + name, kind + "/" + name));
    if (names.size) $("site").append(options);
  }
  updateWorkOptions();
  const categoryValues = data.entries.map(entry => entry.category);
  selectValues("category", categoryValues, categoryLabel);
  createFilterButtons();
  window.addEventListener("storage", event => {
    if (event.key === null) {
      for (const state of manualStates) state.entries.clear();
      releases.forEach(updateReleaseBadges);
    } else {
      const state = manualStates.find(item => event.key.startsWith(item.keyPrefix));
      if (!state) return;
      const id = event.key.slice(state.keyPrefix.length);
      const info = releases.find(({ entry }) => entry.id === id);
      if (!info) return;
      if (event.newValue === "1") state.entries.add(id);
      else state.entries.delete(id);
      updateReleaseBadges(info);
    }
    refresh();
  });
  $("company").addEventListener("change", () => {
    updateWorkOptions();
    refresh();
  });
  $("query").addEventListener("input", refresh);
  document.addEventListener("keydown", event => {
    if (event.key !== "/" || event.altKey || event.ctrlKey || event.metaKey ||
        event.target.matches("input, select, textarea") || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    $("query").focus();
    $("query").select();
  });
  for (const id of ["work", "priority", "category", "shop", "sort", "site", "site-state"]) $(id).addEventListener("change", refresh);
  $("filter-toggle").addEventListener("click", () => {
    const expanded = $("filter-toggle").getAttribute("aria-expanded") !== "true";
    $("filter-toggle").setAttribute("aria-expanded", String(expanded));
  });
  $("reset").addEventListener("click", () => $("clear").click());
  $("clear").addEventListener("click", () => {
    for (const id of ["query", "company", "work", "priority", "category", "shop", "site", "site-state"]) $(id).value = "";
    activeDetail = 0;
    updateWorkOptions();
    clearStateFilters();
    selectedRelease?.choose?.(0);
    $("query").focus();
  });
  $("audit-open").addEventListener("click", openSiteReport);
  $("audit-close").addEventListener("click", () => $("audit-dialog").close());
  setupOfferPanel();
  $("copy-visible").title = "絞り込み結果に含まれる入手可能な音源リンクをコピーします";
  $("copy-visible").addEventListener("click", () => copy(copiedLinks.join(" ")));
  $("expand").addEventListener("click", () => {
    const allOpen = updateExpand();
    for (const info of visibleReleases) setExpanded(info, !allOpen);
    updateExpand();
  });
  $("clear").hidden = releases.length === 0;
  splitView.addEventListener("change", updateLayout);
  refresh();
  updateLayout();
}
