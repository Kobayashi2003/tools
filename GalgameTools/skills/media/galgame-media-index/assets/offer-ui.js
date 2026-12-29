const refreshConfig = JSON.parse($("index-refresh").textContent);
const refreshTargets = refreshConfig.targets || {};
const marketsByHost = {
  "www.suruga-ya.jp": "駿河屋", "www.suruga-ya.com": "駿河屋",
  "jp.mercari.com": "メルカリ", "auctions.yahoo.co.jp": "Yahoo!オークション",
  "paypayfleamarket.yahoo.co.jp": "Yahoo!フリマ"
};
const refreshPanel = $("offer-panel");
let offerScopes = [];
let offerJob = null;
let offerBusy = false;
let offerResult = null;
let offerPollTimer;

function marketFor(url) {
  try { return marketsByHost[new URL(url).hostname]; } catch { return undefined; }
}

function refreshable(info, url) {
  const urls = refreshTargets[info.entry.id];
  return Boolean(url ? urls?.includes(url) : urls?.length);
}

function offerSelection(scope) {
  const items = scope.items.filter(info => refreshable(info, scope.url));
  const links = [...new Set(items.flatMap(info => scope.url ? [scope.url] : refreshTargets[info.entry.id]))];
  return { items, links };
}

function setOfferStage(stage) {
  for (const part of refreshPanel.querySelectorAll("[data-offer-stage]")) {
    part.hidden = part.dataset.offerStage !== stage;
  }
}

function openOfferPanel(info = selectedRelease, url, preferred = "visible") {
  if (!refreshPanel.open) refreshPanel.showModal();
  if (offerJob || offerBusy || offerResult) return;
  const work = info && releases.filter(other =>
    other.entry.company === info.entry.company && other.entry.work === info.entry.work);
  offerScopes = [];
  if (url && info) offerScopes.push({ id: "link", label: "この商品リンク", subtitle: info.entry.title, items: [info], url });
  if (work) offerScopes.push({ id: "work", label: "この作品の商品リンク", subtitle: info.entry.work, items: work });
  offerScopes.push({ id: "visible", label: "絞り込み結果の商品リンク", items: [...visibleReleases] });
  if (url) preferred = "link";
  const choices = [];
  for (const scope of offerScopes) {
    const total = offerSelection(scope).links.length;
    const label = element("label", "", "offer-scope");
    const input = Object.assign(element("input"), { type: "radio", name: "offer-scope", value: scope.id, disabled: !total });
    const text = element("span");
    text.append(element("strong", scope.label));
    if (scope.subtitle) text.append(element("small", scope.subtitle));
    label.append(input, text, element("span", total + "件", "offer-scope-count"));
    choices.push(label);
    input.addEventListener("change", () => setupOfferMarkets());
  }
  $("offer-scopes").replaceChildren(...choices);
  const preferredChoice = [...refreshPanel.querySelectorAll("[name=offer-scope]:enabled")].find(input => input.value === preferred)
    || refreshPanel.querySelector("[name=offer-scope]:enabled");
  if (preferredChoice) preferredChoice.checked = true;
  setupOfferMarkets();
  setOfferStage("select");
}

function setupOfferMarkets() {
  const choice = refreshPanel.querySelector("[name=offer-scope]:checked")?.value;
  const scope = offerScopes.find(item => item.id === choice);
  const select = $("offer-market");
  select.replaceChildren(new Option("すべての販売先", ""));
  const links = scope ? offerSelection(scope).links : [];
  const counts = new Map();
  for (const url of links) {
    const market = marketFor(url);
    counts.set(market, (counts.get(market) || 0) + 1);
  }
  for (const [market, amount] of counts) select.add(new Option(market + "（" + amount + "件）", market));
  if (choice === "visible" && counts.has($("shop").value)) select.value = $("shop").value;
  select.disabled = counts.size < 2;
  updateOfferSelection();
}

function updateOfferSelection() {
  const choice = refreshPanel.querySelector("[name=offer-scope]:checked")?.value;
  const scope = offerScopes.find(item => item.id === choice);
  const filtered = scope ? offerSelection(scope).links.filter(url => !$("offer-market").value || marketFor(url) === $("offer-market").value) : [];
  $("offer-start").disabled = !filtered.length;
  $("offer-start").textContent = filtered.length ? filtered.length + "件を確認" : "確認を開始";
  $("offer-selection-note").textContent = filtered.length
    ? "在庫・価格・送料を確認します。" : "選択した範囲に確認対象の商品リンクがありません。";
  return scope && { ids: offerSelection(scope).items.map(info => info.entry.id), urls: filtered };
}

async function offerRequest(path, body) {
  const options = { headers: { "X-Media-Index": refreshConfig.key }, signal: AbortSignal.timeout(6000), credentials: "omit" };
  if (body !== undefined) {
    Object.assign(options, { method: "POST", body: JSON.stringify(body) });
    options.headers["Content-Type"] = "application/json";
  }
  let response;
  try {
    response = await fetch("http://127.0.0.1:" + refreshConfig.port + path, options);
  } catch {
    throw Error("確認ツールに接続できません。ツールを起動し、索引と同じポートを使用しているか確認してください。");
  }
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 403 || response.status === 501)
      throw Error("確認ツールを再起動し、この索引を開き直してください。");
    const error = Error(data.message || "確認状況を読み込めませんでした。");
    error.status = response.status;
    throw error;
  }
  return data;
}

function updateOfferButton() {
  const button = $("refresh-visible");
  button.hidden = !Object.keys(refreshTargets).length;
  button.disabled = !offerJob && !offerResult && !visibleReleases.some(info => refreshable(info));
  button.textContent = offerJob ? "確認状況を見る" : offerResult ? "確認結果を見る" : "販売状況を更新";
}

function rememberOfferJob(id) {
  offerJob = id;
  updateOfferButton();
  try {
    const key = "media-index:active-offer-job:" + refreshConfig.index;
    if (id) sessionStorage.setItem(key, id);
    else sessionStorage.removeItem(key);
  } catch {}
}

async function startOfferCheck(selection) {
  if (!selection?.urls.length || offerBusy || offerJob) return;
  offerBusy = true;
  offerResult = null;
  $("offer-start").disabled = true;
  $("offer-selection-note").textContent = "確認ツールに接続中…";
  try {
    const job = await offerRequest("/jobs", { index: refreshConfig.index, ...selection });
    rememberOfferJob(job.id);
    setOfferStage("running");
    $("offer-progress").removeAttribute("value");
    $("offer-running-text").textContent = "商品ページを確認しています…";
    $("offer-stop").disabled = false;
    $("offer-progress-count").textContent = "";
    pollOfferJob();
  } catch (error) {
    updateOfferSelection();
    $("offer-selection-note").textContent = error.message;
  } finally {
    offerBusy = false;
  }
}

function applyOfferUpdates(updates) {
  for (const info of releases) {
    if (!Object.hasOwn(updates, info.entry.id)) continue;
    const { offers, review } = updates[info.entry.id];
    info.entry.offers = offers;
    info.entry.siteReview.offers = review;
    Object.assign(info, releaseData(info.entry));
    const destination = info.body?.parentElement;
    const expanded = destination?.querySelectorAll("details.other-results[open]") || [];
    const openDetails = new Set(Array.from(expanded, node => node.parentElement.querySelector("h2")?.textContent));
    const scroll = destination?.scrollTop;
    info.body = null;
    if (destination) {
      mountDetail(info, destination);
      destination.querySelectorAll("details.other-results").forEach(node => {
        node.open = openDetails.has(node.parentElement.querySelector("h2")?.textContent);
      });
      destination.scrollTop = scroll;
    }
    updateReleaseBadges(info);
  }
  updateShopChoices();
  refresh();
}

function offerOutcomeRow(result) {
  const row = element("li", "", "offer-outcome");
  const link = webLink(result.url, result.title);
  const head = element("div", "", "line");
  head.append(badge(result.status ? offerLabels[result.status] : "確認できず", result.status || "blocked"));
  head.append(element("span", marketFor(result.url), "meta"));
  if (link) row.append(link);
  row.append(head);
  if (result.changed) {
    const before = offerQuote(result.before);
    const after = offerQuote(result.after);
    if (before !== after) row.append(element("p", before + " → " + after, "meta"));
  }
  if (!result.status) row.append(element("p", result.note, "note"));
  return row;
}

function offerQuote(record) {
  return [offerLabels[record.status], displayPrice(record.price), offerField(record.shipping), offerField(record.saleType)]
    .filter(Boolean).join(" / ");
}

function showOfferPauses(pauses) {
  $("offer-paused").hidden = !pauses.length;
  $("offer-paused-count").textContent = pauses.length + "サイト";
  const rows = pauses.map(({ url, note, deferred }) => {
    const row = element("li", "", "offer-outcome");
    const names = element("div", "", "line");
    names.append(badge("アクセス制限", "blocked"), element("span", marketFor(url)));
    row.append(names, element("p", note, "note"));
    if (deferred) row.append(element("p", "同じサイトの残り" + deferred + "件は保留しました。", "meta"));
    row.append(webLink(url, "商品ページで案内を確認"));
    return row;
  });
  $("offer-paused-rows").replaceChildren(...rows);
}

function showOfferResult() {
  const result = offerResult;
  const changes = result.outcomes.filter(row => row.changed);
  const unconfirmed = result.outcomes.filter(row => !row.status && !row.accessLimited);
  const stable = result.outcomes.filter(row => row.status && !row.changed).length;
  const deferred = result.deferred ?? 0;
  const cancelled = result.total - result.done - deferred;
  const pauses = result.pauses ?? [];
  const pausedHosts = new Set(pauses.map(({ url }) => new URL(url).hostname));
  const retryable = unconfirmed.filter(({ url }) => !pausedHosts.has(new URL(url).hostname));
  showOfferPauses(pauses);
  $("offer-result-title").textContent = result.state === "cancelled" ? "確認を中止しました" : "確認結果を保存しました";
  $("offer-result-summary").textContent = result.total + "件中" + result.done + "件のページを確認"
    + (deferred ? "、同じサイトの" + deferred + "件を保留" : "")
    + (result.skipped ? "（別の操作で更新された" + result.skipped + "件は反映していません）" : "");
  for (const [id, rows] of [["changed", changes], ["unconfirmed", unconfirmed]]) {
    $("offer-" + id).hidden = !rows.length;
    $("offer-" + id + "-count").textContent = rows.length + "件";
    $("offer-" + id + "-rows").replaceChildren(...rows.map(offerOutcomeRow));
  }
  $("offer-stable").textContent = "変更なし " + stable + "件"
    + (cancelled ? "　中止により未確認 " + cancelled + "件" : "");
  $("offer-retry").hidden = !retryable.length;
  $("offer-retry").onclick = async () => {
    const urls = retryable.map(row => row.url);
    const ids = Object.keys(result.updates);
    $("offer-result-error").hidden = true;
    $("offer-retry").disabled = true;
    try {
      const next = await offerRequest("/jobs", { index: refreshConfig.index, ids, urls });
      offerResult = null;
      rememberOfferJob(next.id);
      setOfferStage("running");
      $("offer-stop").disabled = false;
      pollOfferJob();
    } catch (error) {
      $("offer-result-error").textContent = error.message;
      $("offer-result-error").hidden = false;
    } finally {
      $("offer-retry").disabled = false;
    }
  };
  $("offer-result-error").hidden = true;
  setOfferStage("result");
}

async function pollOfferJob() {
  if (!offerJob) return;
  try {
    const result = await offerRequest("/jobs/" + offerJob);
    $("offer-progress").max = result.total;
    const deferred = result.deferred ?? 0;
    $("offer-progress").value = result.done + deferred;
    if (result.state === "running" || result.state === "saving") {
      $("offer-running-text").textContent = result.state === "saving" ? "結果を索引に保存しています…"
        : result.cancel ? "表示中の商品ページを確認してから中止します…" : (result.current ? marketFor(result.current) + "を確認中" : "確認の準備中…");
      $("offer-progress-count").textContent = result.done + " / " + result.total + "件"
        + (deferred ? "（保留 " + deferred + "件）" : "");
      $("offer-stop").disabled = result.cancel || result.state === "saving";
      offerPollTimer = setTimeout(pollOfferJob, 850);
      return;
    }
    rememberOfferJob(null);
    if (result.state === "error") throw Error(result.message);
    applyOfferUpdates(result.updates);
    offerResult = result;
    updateOfferButton();
    showOfferResult();
    if (!refreshPanel.open) notify("販売状況の確認結果を保存しました");
  } catch (error) {
    if (error.status === 404) {
      rememberOfferJob(null);
      error.message = "前回の確認状況を読み込めません。対象を選び直して、もう一度お試しください。";
    }
    $("offer-stop").disabled = true;
    $("offer-running-text").textContent = error.message;
    $("offer-reconnect").hidden = !offerJob;
    $("offer-back").hidden = Boolean(offerJob);
  }
}

function resetOfferPanel() {
  offerResult = null;
  updateOfferButton();
  $("offer-reconnect").hidden = true;
  $("offer-back").hidden = true;
  openOfferPanel();
}

function setupOfferPanel() {
  $("refresh-visible").addEventListener("click", () => openOfferPanel());
  $("offer-market").addEventListener("change", updateOfferSelection);
  $("offer-start").addEventListener("click", () => startOfferCheck(updateOfferSelection()));
  $("offer-close").addEventListener("click", () => refreshPanel.close());
  refreshPanel.addEventListener("close", () => {
    if (offerResult) {
      offerResult = null;
      updateOfferButton();
    }
  });
  $("offer-again").addEventListener("click", resetOfferPanel);
  $("offer-back").addEventListener("click", resetOfferPanel);
  $("offer-reconnect").addEventListener("click", () => {
    $("offer-reconnect").hidden = true;
    clearTimeout(offerPollTimer);
    pollOfferJob();
  });
  $("offer-stop").addEventListener("click", async () => {
    if (!offerJob) return;
    $("offer-stop").disabled = true;
    try {
      await offerRequest("/jobs/" + offerJob + "/cancel", {});
      $("offer-running-text").textContent = "表示中の商品ページを確認してから中止します…";
    } catch (error) {
      $("offer-running-text").textContent = error.message;
    }
  });
  if (!refreshConfig.key) return;
  try {
    const pending = sessionStorage.getItem("media-index:active-offer-job:" + refreshConfig.index);
    if (pending) {
      rememberOfferJob(pending);
      setOfferStage("running");
      pollOfferJob();
    }
  } catch {}
}
