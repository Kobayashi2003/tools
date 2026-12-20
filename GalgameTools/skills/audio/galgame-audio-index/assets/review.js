"use strict";

// The same per-site records drive the audit, filters and detail view.
const reviewDefaults = JSON.parse(document.getElementById("review-sites").textContent);
const reviewLabels = { release: "商品・版", artwork: "画像", sources: "音源", offers: "店舗・中古", digitalOffers: "正規配信" };
const reviewStates = { done: "調査済み", none: "該当なし", verify: "要確認", blocked: "確認不可", unchecked: "未調査・記録なし" };
let pagePlan = {};

function siteName(name, row) {
  if (name === "Yahoo!" && row?.url) {
    const market = marketFor(row.url);
    return market?.startsWith("Yahoo!") ? market : name;
  }
  return displayMarket(name);
}

function hasStock(row) {
  return row.status === "available" && row.refreshCheck?.confirmed !== false;
}

function reviewState(rows) {
  if (rows.some(r => r.status === "blocked" || r.refreshCheck?.confirmed === false)) return "blocked";
  if (rows.some(r => r.status === "verify" || (r.status !== "unchecked" && r.remaining?.trim()))) return "verify";
  if (!rows.length || rows.some(r => !r.checkedAt || !r.note?.trim() || r.status === "unchecked")) return "unchecked";
  return rows.every(r => r.status === "not_found") ? "none" : "done";
}

function reviewGroups(entry) {
  return Object.entries(reviewDefaults).map(([kind, defaults]) => {
    const records = Object.create(null);
    const info = kind === "release" || kind === "artwork";
    const offers = kind === "offers" || kind === "digitalOffers";
    const input = info ? entry.siteChecks?.[kind] : entry[kind];
    for (const [name, rows] of Object.entries(input || {})) {
      for (const row of rows) {
        const canonical = siteName(name, row);
        (records[canonical] ??= []).push(row);
      }
    }
    const explicit = entry.sitePlan?.[kind] ?? pagePlan[kind];
    const legacy = offers && entry.offerReviewScope ? entry.offerReviewScope[kind] || [] : undefined;
    const deferred = kind === "sources" && isSourceReviewDeferred(entry);
    const required = explicit ?? legacy ?? (deferred || entry.localState === "archived" ? [] : defaults);
    const names = [...new Set(required.flatMap(n => n === "Yahoo!" && kind === "offers"
      ? ["Yahoo!オークション", "Yahoo!フリマ"] : [displayMarket(n)]))];
    const sites = names.map(name => {
      const rows = (records[name] || []).filter(row => row.status !== "not_applicable");
      const state = reviewState(rows);
      return { name, rows, state, key: kind + "/" + name, done: ["done", "none"].includes(state) };
    });
    const complete = sites.filter(s => s.done).length;
    return { kind, label: reviewLabels[kind], info, offers, sites, names, complete, records, deferred: deferred && !explicit };
  });
}

function inSiteScope(info, site, state) {
  if (!site && !state) return true;
  if (!site && state === "done") return info.sites.length > 0 && !info.gaps;
  return info.sites.some(s => (!site || s.key === site) && (!state ||
    (state === "open" ? !s.done : state === "done" ? s.done : s.state === state)));
}

function reviewSummary(info) {
  const panel = element("div", "", "coverage");
  panel.append(element("p", "商品ごとの調査記録です。未確認のページや候補が残る場合は完了数に含めません。", "note"));
  for (const group of info.groups) {
    const line = element("div", "", "coverage-row");
    line.append(element("strong", group.label));
    const ratio = group.sites.length ? group.complete + " / " + group.sites.length : group.deferred ? "調査保留" : "対象外";
    const progress = element("span", ratio);
    if (group.sites.length && group.complete === group.sites.length) progress.className = "complete";
    line.append(progress);
    const details = element("div", "", "site-status");
    for (const s of group.sites) {
      const cell = element("details");
      cell.dataset.site = s.key;
      const summary = element("summary");
      const status = s.rows.length ? (s.state === "unchecked" ? "未調査" : reviewStates[s.state]) : "記録なし";
      summary.append(element("span", s.name), badge(status, s.done ? "archived" : s.state));
      cell.append(summary);
      for (const row of s.rows) {
        const record = element("div", "", "note");
        const status = group.info ? (row.status === "found" ? "該当あり" : reviewStates[row.status === "not_found" ? "none" : row.status]) :
          (group.offers ? offerLabels : sourceLabels)[row.status];
        record.append(element("strong", [status, row.checkedAt].filter(Boolean).join("　")));
        if (row.url) record.append(" ", webLink(row.url, "確認先"));
        if (row.postUrl) record.append(" ", webLink(row.postUrl, "投稿"));
        if (row.query) record.append(element("p", row.query, "note"));
        if (row.note) record.append(researchNote(row.note));
        if (row.remaining) record.append(element("p", "残りの確認事項　" + row.remaining, "note"));
        if (row.refreshCheck?.note) record.append(researchNote(row.refreshCheck.note));
        cell.append(record);
      }
      if (!s.rows.length) cell.append(element("p", "この調査先の個別記録はありません。", "note"));
      details.append(cell);
    }
    if (group.info) {
      for (const [name, rows] of Object.entries(group.records)) {
        if (group.names.includes(name)) continue;
        for (const row of rows) {
          const old = element("div", [displayMarket(name), "対象外の記録", row.checkedAt].filter(Boolean).join("　"), "note");
          if (row.note) old.append(researchNote(row.note));
          if (row.url) old.append(" ", webLink(row.url, "確認先"));
          details.append(old);
        }
      }
    }
    line.append(details);
    panel.append(line);
  }
  return panel;
}


function showSiteMatches(key, label, items) {
  const title = $("audit-selection").querySelector("h3");
  title.textContent = label + "（" + items.length + "件）";
  $("audit-selection").hidden = false;
  $("audit-products").replaceChildren(...items.map(info => {
    const button = element("button", info.entry.title);
    button.addEventListener("click", () => {
      $("audit-dialog").close();
      activeDetail = 2;
      if (splitView.matches) selectRelease(info);
      else setExpanded(info, true);
      info.choose(2);
      const row = [...info.body.querySelectorAll("[data-site]")].find(n => n.dataset.site === key);
      if (row) {
        row.open = true;
        row.querySelector("summary").focus({preventScroll:true});
        if (splitView.matches) info.article.scrollIntoView({block:"nearest"});
        row.scrollIntoView({block:"center"});
      }
    });
    return button;
  }));
  title.focus();
  title.scrollIntoView({block:"nearest"});
}

function openSiteReport() {
  const rows = $("audit-rows");
  rows.replaceChildren();
  $("audit-selection").hidden = true;
  const complete = visibleReleases.filter(info => info.states.includes("complete")).length;
  $("audit-info").textContent = "表示中の" + visibleReleases.length + "件のうち全調査先を確認済み " + complete +
    "件。該当なしも調査済みに含みます。件数を選ぶと商品を表示します。";
  for (const [kind, label] of Object.entries(reviewLabels)) {
    const sites = new Map();
    for (const info of visibleReleases) {
      const group = info.groups.find(group => group.kind === kind);
      for (const site of group.sites) {
        if (!sites.has(site.name)) sites.set(site.name, {done:[], verify:[], blocked:[], unchecked:[]});
        sites.get(site.name)[site.done ? "done" : site.state].push(info);
      }
    }
    if (!sites.size) continue;
    const band = rows.insertRow();
    const heading = element("th", label);
    heading.colSpan = 6;
    band.append(heading);
    for (const [name, groups] of sites) {
      const line = rows.insertRow();
      line.append(element("th", name));
      line.insertCell().textContent = Object.values(groups).reduce((sum,list) => sum + list.length, 0);
      for (const [state, items] of Object.entries(groups)) {
        const cell = line.insertCell();
        if (!items.length) {
          cell.textContent = "—";
          continue;
        }
        const caption = [label, name, reviewStates[state]].join(" / ");
        const button = element("button", String(items.length), state);
        button.setAttribute("aria-label", caption + " " + items.length + "件");
        button.addEventListener("click", () => showSiteMatches(kind + "/" + name, caption, items));
        cell.append(button);
      }
    }
  }
  if (!rows.children.length) $("audit-info").textContent = "表示中の商品に調査対象のサイトはありません。";
  $("audit-dialog").showModal();
  $("audit-dialog").scrollTop = 0;
}
