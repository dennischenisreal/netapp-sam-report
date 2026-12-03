async (page) => {
  const baseUrl = new URL(".", page.url()).href;
  const checks = [];
  const browserErrors = [];
  const externalRequests = [];
  const screenshotRoot = "output/playwright/review-20261129-r2/";
  page.on("pageerror", error => browserErrors.push(String(error)));
  page.on("request", request => {
    if (!request.url().startsWith(baseUrl) && !request.url().startsWith("data:")) externalRequests.push(request.url());
  });
  function check(name, condition) {
    if (!condition) throw new Error(name);
    checks.push(name);
  }
  const sites = await page.evaluate(() => JSON.parse(document.getElementById("report-data").textContent).sites.map(item => ({
    slug:item.slug, cloud_states:item.cloud_states, counts:item.counts
  })));
  check("index_four_sites", sites.length === 4 && await page.locator(".site-grid article").count() === 4);
  await page.screenshot({path:screenshotRoot+"index.png",fullPage:true});
  for (const site of sites) {
    await page.goto(baseUrl + site.slug + ".html");
    check(site.slug+":overview_cards", await page.locator(".cards .card").count() === 4);
    check(site.slug+":no_body_overflow", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path:screenshotRoot+site.slug+"-overview.png",fullPage:true});
    const clusterOptions = await page.locator("#cluster option").count();
    if (clusterOptions > 1) {
      const firstCluster = await page.locator("#cluster option").nth(1).getAttribute("value");
      await page.locator("#cluster").selectOption(firstCluster);
      check(site.slug+":cluster_filter", await page.locator("#cluster").inputValue() === firstCluster);
      await page.locator("#cluster").selectOption("");
    }
    const modules = await page.locator("[data-module]").evaluateAll(buttons => buttons.map(button=>button.dataset.module));
    check(site.slug+":merged_fg_navigation", modules.includes("fg_groups") &&
      !modules.includes("fg_members") && !modules.includes("fg_nodes") &&
      await page.locator('[data-module="fg_groups"]').innerText() === "Flexgroup");
    check(site.slug+":synthetic_role_evidence_not_name", await page.evaluate(() =>
      portRoles({name:"EXAMPLE-intercluster",source_values:{"端口用途（Role）":"data（数据）"}}).join()==="data" &&
      portRoles({name:"EXAMPLE-data",source_values:{"端口用途（Role）":"未知"}}).join()==="unknown" &&
      portRoles({source_values:{"端口用途":"data（业务口） + intercluster（集群间通信）（共用）"}}).join()==="data,intercluster" &&
      portRoles({source_values:{"端口用途":"data（用途未确认）","ASUP 物理 Role":"data"}}).join()==="unknown" &&
      portRoles({source_values:{"端口用途":"未知","端口用途（Role）":"data"}}).join()==="unknown"));
    check(site.slug+":format_boundaries", await page.evaluate(() =>
      numberText(12345.6789,"ops/s")==="12,346" &&
      numberText(0.1,"ops/s")==="0" && numberText(0,"ops/s")==="0" &&
      numberText(0.0001,"ms")==="0.00" && numberText(3.1415926,"ms")==="3.14" &&
      numberText(999.999,"MiB/s")==="1,000.00 MiB/s" &&
      numberText(1000,"MiB/s")==="1,000.00 MiB/s" &&
      numberText(1000.01,"MiB/s")==="0.98 GiB/s" &&
      numberText(1024,"MiB/s")==="1.00 GiB/s" &&
      numberText(4096,"MiB/s")==="4.00 GiB/s" &&
      numberText(0,"MiB/s")==="0.00 MiB/s" &&
      numberText(null,"ms")==="n.a." && numberText(null,"MiB/s")==="n.a."));
    check(site.slug+":synthetic_no_cv_severe_grade", await page.evaluate(() =>
      fgAssessment({source_values:{"观察结论":"低负载，不判断偏斜"},metrics:{iops_cv:{value:999}}}).kind==="low" &&
      fgAssessment({source_values:{"观察结论":"条件不足，不判断偏斜"},metrics:{iops_cv:{value:999}}}).kind==="unknown" &&
      fgAssessment({source_values:{"观察结论":"未知新结论"}}).kind==="unknown"));
    for (const moduleName of modules.filter(name=>!["overview","method"].includes(name))) {
      await page.locator(`[data-module="${moduleName}"]`).click();
      if (moduleName === "fg_groups") {
        const groups = await page.evaluate(() => report.sites[0].records.filter(record=>record.object_type==="fg_groups")
          .map(record=>({id:record.object_id,key:record.key,source:record.source_values["观察结论"]})));
        check(site.slug+":fg_all_groups", await page.locator("#fg-groups tbody tr").count() === site.counts.fg_groups);
        check(site.slug+":fg_source_flags", await page.locator("#fg-groups tr.flagged").count() ===
          groups.filter(record=>record.source==="采样窗口相对不均").length);
        for (const group of groups) {
          await page.locator("#fg-select").selectOption(group.id);
          check(site.slug+":fg:"+group.key+":id_links_and_values", await page.evaluate(parentId => {
            const selected=report.sites[0].records.find(record=>record.object_type==="fg_groups" && record.object_id===parentId);
            const logical=report.sites[0].records.find(record=>record.object_type==="volumes" && record.object_id===parentId);
            const shownMembers=[...document.querySelectorAll("#fg-members tbody [data-object]")].map(button=>button.dataset.object).sort();
            const members=report.sites[0].records.filter(record=>record.object_type==="fg_members" && record.parent_id===parentId).map(record=>record.key).sort();
            const shownNodes=[...document.querySelectorAll("#fg-nodes tbody [data-object]")].map(button=>button.dataset.object).sort();
            const nodes=report.sites[0].records.filter(record=>record.object_type==="fg_nodes" && record.parent_id===parentId).map(record=>record.key).sort();
            const cards=[...document.querySelectorAll("#fg-selected strong")].map(element=>element.textContent);
            return selected && JSON.stringify(shownMembers)===JSON.stringify(members) &&
              JSON.stringify(shownNodes)===JSON.stringify(nodes) &&
              cards[0]===numberText(logical?.metrics.iops_mean.value,"ops/s") &&
              cards[1]===numberText(logical?.metrics.throughput_mean.value,"MiB/s") &&
              cards[2]===numberText(logical?.metrics.latency_mean.value,"ms") &&
              cards[3]===numberText(selected.metrics.coverage.value,"ratio");
          },group.id));
        }
        for (const metric of ["iops_mean","throughput_mean","latency_mean"]) {
          await page.locator("#member-metric").selectOption(metric);
          check(site.slug+":fg_member_chart:"+metric, await page.locator(".bar-row").count() === await page.locator("#fg-members tbody [data-object]").count());
        }
        for (const [kind,source] of [["skew","采样窗口相对不均"],["low","低负载，不判断偏斜"],["normal","未见明显相对热点"],["unknown","条件不足，不判断偏斜"]]) {
          await page.locator("#fg-status").selectOption(kind);
          const expected=groups.filter(group=>group.source===source).length;
          check(site.slug+":fg_status:"+kind, await page.locator("#fg-select option").count() === expected &&
            (expected>0 || await page.locator("#fg-selected").count()===0));
        }
        await page.locator("#fg-status").selectOption("");
        await page.screenshot({path:screenshotRoot+site.slug+"-flexgroup.png",fullPage:true});
        await page.setViewportSize({width:390,height:844});
        check(site.slug+":fg_mobile_no_body_overflow", await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth));
        await page.screenshot({path:screenshotRoot+site.slug+"-flexgroup-mobile.png",fullPage:true});
        await page.setViewportSize({width:1440,height:1080});
        continue;
      }
      check(site.slug+":"+moduleName+":table", await page.locator(".table-wrap table").count() === 1);
      if (moduleName === "network_ports") {
        check(site.slug+":network_default", await page.locator("#metric").inputValue()==="combined_utilization_mean" &&
          await page.locator("#network-role").inputValue()==="data");
        for (const role of ["data","cluster","intercluster","management","unknown","all"]) {
          await page.locator("#network-role").selectOption(role);
          const keys=[];
          do {
            keys.push(...await page.locator("tbody [data-object]").evaluateAll(buttons=>buttons.map(button=>button.dataset.object)));
            if (await page.locator("#next").isDisabled()) break;
            await page.locator("#next").click();
          } while (true);
          const expected=await page.evaluate(selectedRole=>report.sites[0].records.filter(record=>{
            if(record.object_type!=="network_ports") return false;
            const enriched=record.source_values["端口用途"];
            const raw=String(enriched ?? record.source_values["端口用途（Role）"] ?? "").toLowerCase();
            if(selectedRole==="all") return true;
            const tokens=raw.split("+").map(part=>part.trim());
            const business=tokens.some(part=>/^data(?:（|\(|\s|$)/.test(part) && !part.includes("未确认"));
            const management=tokens.some(part=>/^(node-mgmt|cluster-mgmt|management|mgmt)(?:（|\(|\s|$)/.test(part));
            const cluster=tokens.some(part=>/^cluster(?:（|\(|\s|$)/.test(part));
            const intercluster=tokens.some(part=>/^intercluster(?:（|\(|\s|$)/.test(part));
            return ({data:business,cluster,intercluster,management,unknown:!business&&!cluster&&!intercluster&&!management})[selectedRole];
          }).map(record=>record.key).sort(),role);
          check(site.slug+":network_role:"+role, JSON.stringify(keys.sort())===JSON.stringify(expected));
        }
        await page.locator("#network-role").selectOption("data");
        await page.screenshot({path:screenshotRoot+site.slug+"-network.png",fullPage:true});
        await page.setViewportSize({width:390,height:844});
        check(site.slug+":network_mobile_no_body_overflow", await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth));
        await page.screenshot({path:screenshotRoot+site.slug+"-network-mobile.png",fullPage:true});
        await page.setViewportSize({width:1440,height:1080});
      }
      const metricOptions = await page.locator("#metric option").evaluateAll(options=>options.map(option=>option.value));
      for (const metric of metricOptions) {
        await page.locator("#metric").selectOption(metric);
        check(site.slug+":"+moduleName+":"+metric+":chart_state",
          await page.locator(".bars,.empty").count() >= 1);
      }
      await page.locator("#top").selectOption("5");
      check(site.slug+":"+moduleName+":top5", await page.locator(".bar-row").count() <= 5);
      await page.locator("#top").selectOption("10");
      if (moduleName === "fabricpool") {
        for (const command of ["PUT","GET","GET_MULTIRANGE"]) {
          await page.locator("#cloud-command").selectOption(command);
          const names = await page.locator(".bar-name").allTextContents();
          check(site.slug+":cloud:"+command+":split", names.every(name=>name.includes(" / "+command+" / ")));
          check(site.slug+":cloud:"+command+":expected_count", names.length === Math.min(10,site.cloud_states[command] || 0));
        }
        if (!(site.cloud_states.PUT || site.cloud_states.GET || site.cloud_states.GET_MULTIRANGE)) {
          check(site.slug+":cloud_unknown_not_zero", await page.locator(".empty").count() === 1 &&
            (await page.locator("tbody").innerText()).includes("n.a."));
        }
      }
      if (moduleName === "volumes" && site.counts.volumes > 30) {
        const before = await page.locator("tbody tr").first().innerText();
        await page.locator("#next").click();
        check(site.slug+":pagination", before !== await page.locator("tbody tr").first().innerText());
      }
    }
    await page.locator('[data-module="fg_groups"]').click();
    await page.locator("#fg-groups tbody [data-object]").first().click();
    check(site.slug+":object_dialog", await page.locator("dialog[open]").count() === 1);
    check(site.slug+":source_and_minutes", (await page.locator("dialog").innerText()).includes("来源SHA256") &&
      (await page.locator("dialog").innerText()).includes("有效分钟"));
    await page.screenshot({path:screenshotRoot+site.slug+"-object.png",fullPage:true});
    await page.locator('[data-related="fg_members"]').click();
    check(site.slug+":fg_member_link", await page.locator("#fg-members tbody [data-object]").count() > 0);
    await page.locator("#fg-members tbody [data-object]").first().click();
    await page.locator('[data-related="fg_nodes"]').click();
    check(site.slug+":fg_node_link", await page.locator("#fg-node-panel[open]").count() === 1);
    await page.locator('[data-module="volumes"]').click();
    await page.locator("#search").fill("EXAMPLE-NO-MATCH-UI-TEST");
    await page.locator("#search").press("Tab");
    check(site.slug+":search_empty", await page.locator(".empty").count() === 1 &&
      (await page.locator("tbody").innerText()).includes("没有匹配对象"));
    await page.locator("#search").fill("");
    await page.locator("#search").press("Tab");
    await page.setViewportSize({width:390,height:844});
    check(site.slug+":mobile_no_body_overflow", await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path:screenshotRoot+site.slug+"-mobile.png",fullPage:true});
    await page.setViewportSize({width:1440,height:1080});
    await page.locator('[data-module="method"]').click();
    check(site.slug+":method_windows", await page.locator("tbody tr").count() === site.counts.nodes);
    const offlineHtml = await page.content();
    const offlinePage = await page.context().newPage();
    offlinePage.on("pageerror", error => browserErrors.push(String(error)));
    offlinePage.on("request", request => externalRequests.push("offline:"+request.url()));
    await page.context().setOffline(true);
    await offlinePage.setContent(offlineHtml);
    check(site.slug+":offline_embedded_page", await offlinePage.locator(".cards .card").count() === 4);
    await offlinePage.locator('[data-module="fabricpool"]').click();
    check(site.slug+":offline_interaction", await offlinePage.locator("#cloud-command").count() === 1);
    if (!site.cloud_states.PUT && !site.cloud_states.GET && !site.cloud_states.GET_MULTIRANGE) {
      const unknownNames = await offlinePage.locator("tbody [data-object]").allTextContents();
      check(site.slug+":unknown_label", unknownNames.every(name=>name.includes("活动未知")));
    }
    await offlinePage.screenshot({path:screenshotRoot+site.slug+"-cloud.png",fullPage:true});
    await offlinePage.locator('[data-module="network_ports"]').click();
    check(site.slug+":offline_network_default", await offlinePage.locator("#network-role").inputValue()==="data" &&
      await offlinePage.locator("#metric").inputValue()==="combined_utilization_mean");
    await offlinePage.locator('[data-module="fg_groups"]').click();
    check(site.slug+":offline_fg_drilldown", await offlinePage.locator("#fg-selected").count()===1 &&
      await offlinePage.locator("#fg-members tbody [data-object]").count()>0);
    await offlinePage.evaluate(() => {
      const firstVolume = report.sites[0].records.find(record=>record.object_type==="volumes" && record.business_hotspot_eligible);
      firstVolume.name = "界面测试用超长中文卷名".repeat(15);
      firstVolume.object_id = "EXAMPLE-LONG-IDENTITY-".repeat(35);
    });
    await offlinePage.setViewportSize({width:390,height:844});
    await offlinePage.locator('[data-module="volumes"]').click();
    await offlinePage.locator("#search").fill("界面测试用超长中文卷名");
    await offlinePage.locator("#search").press("Tab");
    check(site.slug+":synthetic_long_name_no_overflow", await offlinePage.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const longObject = offlinePage.locator("tbody [data-object]").filter({hasText:"界面测试用超长中文卷名"}).first();
    await longObject.click();
    check(site.slug+":synthetic_long_identity_dialog", await offlinePage.evaluate(() => {
      const dialog = document.querySelector("dialog");
      return dialog.scrollWidth <= dialog.clientWidth + 1;
    }));
    await offlinePage.screenshot({path:screenshotRoot+site.slug+"-long-name-test.png",fullPage:true});
    await offlinePage.close();
    await page.context().setOffline(false);
  }
  for (const [siteIndex,site] of sites.entries()) {
    for (const moduleName of ["overview","nodes","volumes","network_ports","fg_groups","fabricpool","method"]) {
      await page.goto(baseUrl+site.slug+".html");
      await page.locator(`[data-module="${moduleName}"]`).click();
      if (moduleName==="network_ports") {
        await page.locator("#metric").selectOption("rx_throughput_mean");
        await page.locator("#network-role").selectOption("intercluster");
        await page.locator("#top").selectOption("20");
      }
      if (moduleName==="fabricpool") {
        await page.locator("#metric").selectOption("latency_mean");
        await page.locator("#cloud-command").selectOption("GET_MULTIRANGE");
      }
      if (moduleName==="fg_groups") {
        await page.locator("#member-metric").selectOption("throughput_mean");
        await page.locator("#fg-status").selectOption("skew");
      }
      const selectedCluster=await page.locator("#cluster option").nth(1).getAttribute("value");
      await page.locator("#cluster").selectOption(selectedCluster);
      await page.locator("#search").fill("EXAMPLE-SITE-SCOPED-SEARCH");
      await page.locator("#search").press("Tab");
      const nextSite=sites[(siteIndex+1)%sites.length];
      await page.locator("#site").selectOption(nextSite.slug);
      await page.waitForURL(url=>url.pathname.endsWith(nextSite.slug+".html"));
      check(site.slug+":switch:"+moduleName, await page.evaluate(expected =>
        moduleName===expected && document.querySelector("[data-module].active")?.dataset.module===expected &&
        cluster==="" && search==="" && parentFilter===null, moduleName));
      if (moduleName==="network_ports") check(site.slug+":switch_network_filters", await page.evaluate(() =>
        metricName==="rx_throughput_mean" && topCount===20 && networkRole==="intercluster" &&
        document.querySelector("#metric").value===metricName && document.querySelector("#network-role").value===networkRole));
      if (moduleName==="fabricpool") check(site.slug+":switch_cloud_filters", await page.evaluate(() =>
        metricName==="latency_mean" && cloudCommand==="GET_MULTIRANGE"));
      if (moduleName==="fg_groups") check(site.slug+":switch_fg_filters", await page.evaluate(() =>
        memberMetric==="throughput_mean" && flexgroupStatus==="skew"));
      await page.reload();
      check(site.slug+":refresh:"+moduleName, await page.evaluate(expected=>moduleName===expected,moduleName));
    }
  }
  await page.goto(baseUrl+sites[0].slug+".html#module=network_ports&metric=not-real&role=not-real&top=999");
  await page.waitForFunction(()=>moduleName==="network_ports" && metricName==="combined_utilization_mean");
  check("invalid_filter_state_safe_defaults", await page.evaluate(()=>moduleName==="network_ports" &&
    metricName==="combined_utilization_mean" && networkRole==="data" && topCount===10));
  await page.goto(baseUrl+sites[0].slug+".html#module=not-real");
  await page.waitForFunction(()=>moduleName==="overview");
  check("invalid_module_safe_default", await page.locator("[data-module].active").getAttribute("data-module")==="overview");
  check("no_page_errors", browserErrors.length === 0);
  check("no_external_requests", externalRequests.length === 0);
  await page.goto(baseUrl+"index.html");
  return {passed:true,checks:checks.length,details:checks,browserErrors,externalRequests,
    scope:"real browser all sites/modules/metric selectors, filtering/search/paging/FG links, mobile and offline setContent"};
}
