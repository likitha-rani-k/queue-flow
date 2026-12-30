(function () {
  var state = null;
  var alertTimer = null;
  var categoriesLoaded = false;

  var orgNameEl = document.getElementById("org-name");
  var ruleAgingEl = document.getElementById("rule-aging");
  var ruleServiceEl = document.getElementById("rule-service");
  var refreshBtn = document.getElementById("refresh-btn");

  var alertBanner = document.getElementById("alert-banner");
  var alertText = document.getElementById("alert-text");
  var alertClose = document.getElementById("alert-close");

  var statWaitingEl = document.getElementById("stat-waiting");
  var statServingEl = document.getElementById("stat-serving");
  var statCountersEl = document.getElementById("stat-counters");
  var statMissedEl = document.getElementById("stat-missed");

  var registerForm = document.getElementById("register-form");
  var visitorNameInput = document.getElementById("visitor-name");
  var visitorCategorySelect = document.getElementById("visitor-category");
  var issuedBox = document.getElementById("issued-box");

  var searchForm = document.getElementById("search-form");
  var searchTokenInput = document.getElementById("search-token");
  var searchResultBox = document.getElementById("search-result");

  var rejoinForm = document.getElementById("rejoin-form");
  var rejoinTokenInput = document.getElementById("rejoin-token");
  var rejoinLastBtn = document.getElementById("rejoin-last-btn");
  var rejoinLastHint = document.getElementById("rejoin-last-hint");

  var callNextBtn = document.getElementById("call-next-btn");
  var countersGrid = document.getElementById("counters-grid");
  var queuesView = document.getElementById("queues-view");
  var hashTag = document.getElementById("hash-tag");
  var hashView = document.getElementById("hash-view");
  var stackView = document.getElementById("stack-view");

  function makeElement(tag, className, text) {
    var el = document.createElement(tag);
    if (className) {
      el.className = className;
    }
    if (text !== undefined && text !== null) {
      el.textContent = String(text);
    }
    return el;
  }

  function priorityBadgeClass(priority) {
    if (priority === 1) {
      return "badge badge-p1";
    }
    if (priority === 2) {
      return "badge badge-p2";
    }
    if (priority === 3) {
      return "badge badge-p3";
    }
    return "badge badge-p4";
  }

  function statusBadgeClass(status) {
    if (status === "WAITING") {
      return "badge badge-waiting";
    }
    if (status === "SERVING") {
      return "badge badge-serving";
    }
    if (status === "MISSED") {
      return "badge badge-missed";
    }
    return "badge badge-completed";
  }

  function showAlert(message, kind) {
    if (alertTimer !== null) {
      clearTimeout(alertTimer);
      alertTimer = null;
    }
    alertText.textContent = message;
    alertBanner.className = "alert " + (kind === "error" ? "alert-error" : "alert-success");
    if (kind !== "error") {
      alertTimer = setTimeout(function () {
        alertBanner.classList.add("hidden");
      }, 4500);
    }
  }

  function sendRequest(url, options) {
    return fetch(url, options).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var message = data && data.error ? data.error : "Request failed.";
          throw new Error(message);
        }
        return data;
      });
    });
  }

  function postJson(url, payload) {
    return sendRequest(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {})
    });
  }

  function loadState() {
    return sendRequest("/api/state")
      .then(function (data) {
        state = data;
        renderState();
      })
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function populateCategories(categories) {
    if (categoriesLoaded) {
      return;
    }
    visitorCategorySelect.replaceChildren();
    var i;
    for (i = 0; i < categories.length; i++) {
      var cat = categories[i];
      var option = makeElement(
        "option",
        "",
        cat.name + " (Priority " + cat.priority + ")"
      );
      option.value = cat.name;
      visitorCategorySelect.appendChild(option);
    }
    categoriesLoaded = true;
  }

  function renderSummary(data) {
    orgNameEl.textContent = data.organisation;
    ruleAgingEl.textContent = "Aging: > " + data.max_wait_minutes + " min";
    ruleServiceEl.textContent = "Avg service: " + data.avg_service_minutes + " min";

    statWaitingEl.textContent = String(data.summary.waiting_count);
    statServingEl.textContent = String(data.summary.serving_count);
    statCountersEl.textContent = String(data.summary.active_counters);
    statMissedEl.textContent = String(data.summary.missed_count);
  }

  function renderCounters(counters) {
    countersGrid.replaceChildren();
    var i;
    for (i = 0; i < counters.length; i++) {
      (function (counter) {
        var classes = "counter-card";
        if (!counter.active) {
          classes = classes + " is-inactive";
        } else if (counter.current_customer !== null) {
          classes = classes + " is-busy";
        }
        var card = makeElement("article", classes);

        var head = makeElement("div", "counter-head");
        head.appendChild(makeElement("h3", "counter-title", "Counter " + counter.id));
        head.appendChild(
          makeElement(
            "span",
            counter.active ? "badge badge-active" : "badge badge-inactive",
            counter.active ? "Active" : "Inactive"
          )
        );
        card.appendChild(head);

        card.appendChild(
          makeElement("div", "counter-served", "Served today: " + counter.served_count)
        );

        var body = makeElement("div", "counter-body");
        if (counter.current_customer !== null) {
          var customer = counter.current_customer;
          body.appendChild(makeElement("div", "serving-token", customer.token_label));
          body.appendChild(makeElement("div", "serving-name", customer.name));
          var pillRow = makeElement("div", "");
          pillRow.appendChild(
            makeElement("span", priorityBadgeClass(customer.priority), customer.category)
          );
          body.appendChild(pillRow);
        } else {
          body.appendChild(
            makeElement(
              "div",
              "counter-idle",
              counter.active ? "Ready for next visitor" : "Counter closed"
            )
          );
        }
        card.appendChild(body);

        var actions = makeElement("div", "counter-actions");
        var completeBtn = makeElement("button", "btn btn-success btn-sm", "Complete");
        completeBtn.type = "button";
        completeBtn.disabled = !counter.active || counter.current_customer === null;
        completeBtn.addEventListener("click", function () {
          handleComplete(counter.id);
        });

        var noshowBtn = makeElement("button", "btn btn-danger btn-sm", "No-show");
        noshowBtn.type = "button";
        noshowBtn.disabled = !counter.active || counter.current_customer === null;
        noshowBtn.addEventListener("click", function () {
          handleNoshow(counter.id);
        });

        actions.appendChild(completeBtn);
        actions.appendChild(noshowBtn);
        card.appendChild(actions);

        countersGrid.appendChild(card);
      })(counters[i]);
    }
  }

  function renderQueues(queues) {
    queuesView.replaceChildren();
    var i;
    for (i = 0; i < queues.length; i++) {
      var queue = queues[i];
      var row = makeElement("div", "queue-row");

      var meta = makeElement("div", "queue-meta");
      var nameRow = makeElement("div", "queue-name-row");
      nameRow.appendChild(
        makeElement("span", priorityBadgeClass(queue.priority), "P" + queue.priority)
      );
      nameRow.appendChild(makeElement("strong", "", queue.label));
      meta.appendChild(nameRow);
      meta.appendChild(
        makeElement(
          "span",
          "queue-size",
          "queues[" + (queue.priority - 1) + "] · " + queue.size + " waiting"
        )
      );
      row.appendChild(meta);

      var strip = makeElement("div", "chain-strip");
      if (queue.items.length === 0) {
        strip.appendChild(makeElement("span", "empty-note", "Empty queue"));
      } else {
        var j;
        for (j = 0; j < queue.items.length; j++) {
          if (j > 0) {
            strip.appendChild(makeElement("span", "arrow", "→"));
          }
          var item = queue.items[j];
          var chipClass = item.is_overdue ? "node-chip is-overdue" : "node-chip";
          var chip = makeElement("span", chipClass);
          chip.appendChild(makeElement("span", "node-token", item.token_label));
          chip.appendChild(makeElement("span", "", item.name));
          chip.appendChild(
            makeElement("span", "node-sub", item.wait_minutes_elapsed + "m")
          );
          if (item.is_overdue) {
            chip.appendChild(makeElement("span", "badge badge-aging", "Aging"));
          }
          strip.appendChild(chip);
        }
      }
      row.appendChild(strip);
      queuesView.appendChild(row);
    }
  }

  function renderHashTable(hashTable) {
    hashTag.textContent =
      "HashTable (" + hashTable.size + " buckets, token % " + hashTable.size + ")";
    hashView.replaceChildren();
    var i;
    for (i = 0; i < hashTable.buckets.length; i++) {
      var bucket = hashTable.buckets[i];
      var row = makeElement(
        "div",
        bucket.items.length > 0 ? "bucket-row has-items" : "bucket-row"
      );
      row.appendChild(makeElement("span", "bucket-index", "[" + bucket.index + "]"));

      var chain = makeElement("div", "chain-strip");
      if (bucket.items.length === 0) {
        chain.appendChild(makeElement("span", "empty-note", "None"));
      } else {
        var j;
        for (j = 0; j < bucket.items.length; j++) {
          if (j > 0) {
            chain.appendChild(makeElement("span", "arrow", "→"));
          }
          var entry = bucket.items[j];
          var chip = makeElement("span", "node-chip");
          chip.appendChild(makeElement("span", "node-token", entry.token_label));
          chip.appendChild(makeElement("span", "node-sub", entry.name));
          chip.appendChild(makeElement("span", statusBadgeClass(entry.status), entry.status));
          chain.appendChild(chip);
        }
      }
      row.appendChild(chain);
      hashView.appendChild(row);
    }
  }

  function renderMissedStack(stackItems) {
    stackView.replaceChildren();
    var nextMissed = null;
    var i;
    for (i = 0; i < stackItems.length; i++) {
      if (!stackItems[i].stale) {
        nextMissed = stackItems[i];
        break;
      }
    }

    if (nextMissed === null) {
      rejoinLastHint.textContent = "No active missed visitors on the stack.";
      rejoinLastBtn.disabled = true;
    } else {
      rejoinLastHint.textContent =
        "Next to rejoin: " + nextMissed.token_label + " (" + nextMissed.name + ").";
      rejoinLastBtn.disabled = false;
    }

    if (stackItems.length === 0) {
      stackView.appendChild(makeElement("div", "empty-note", "Missed stack is empty."));
      return;
    }

    for (i = 0; i < stackItems.length; i++) {
      var item = stackItems[i];
      var cardClass = "stack-card";
      if (i === 0) {
        cardClass = cardClass + " is-top";
      }
      if (item.stale) {
        cardClass = cardClass + " is-stale";
      }
      var card = makeElement("div", cardClass);
      var left = makeElement("div", "stack-left");
      if (i === 0) {
        left.appendChild(makeElement("span", "top-marker", "Top"));
      }
      left.appendChild(makeElement("span", "node-token", item.token_label));
      left.appendChild(makeElement("span", "", item.name));
      card.appendChild(left);

      if (item.stale) {
        card.appendChild(
          makeElement("span", "badge badge-completed", "Rejoined (stale)")
        );
      } else {
        card.appendChild(makeElement("span", "badge badge-missed", "MISSED"));
      }
      stackView.appendChild(card);
    }
  }

  function renderState() {
    if (!state) {
      return;
    }
    populateCategories(state.categories);
    renderSummary(state);
    renderCounters(state.counters);
    renderQueues(state.queues);
    renderHashTable(state.hash_table);
    renderMissedStack(state.missed_stack);
  }

  function renderIssuedToken(customer, waitText) {
    issuedBox.replaceChildren();
    issuedBox.appendChild(
      makeElement("div", "issued-token", "Token " + customer.token_label)
    );
    issuedBox.appendChild(
      makeElement(
        "div",
        "issued-meta",
        customer.name + " · " + customer.category + " · Wait: " + waitText
      )
    );
    issuedBox.classList.remove("hidden");
  }

  function appendResultDetail(container, label, value) {
    var item = makeElement("div", "");
    item.appendChild(makeElement("span", "result-item-label", label + ": "));
    item.appendChild(makeElement("span", "result-item-value", value));
    container.appendChild(item);
  }

  function renderSearchResult(data) {
    searchResultBox.replaceChildren();
    var top = makeElement("div", "result-top");
    top.appendChild(makeElement("span", "result-token", data.token_label));
    top.appendChild(makeElement("span", statusBadgeClass(data.status), data.status));
    searchResultBox.appendChild(top);

    var details = makeElement("div", "result-details");
    appendResultDetail(details, "Visitor", data.name);
    appendResultDetail(details, "Category", data.category);
    appendResultDetail(
      details,
      "Counter",
      data.counter_id !== null ? "Counter " + data.counter_id : "—"
    );
    appendResultDetail(
      details,
      "Est. wait",
      data.estimated_wait_text !== null ? data.estimated_wait_text : "—"
    );
    searchResultBox.appendChild(details);

    if (data.status === "MISSED") {
      var rejoinBtn = makeElement(
        "button",
        "btn btn-warning btn-sm btn-block",
        "Rejoin " + data.token_label + " Now"
      );
      rejoinBtn.type = "button";
      rejoinBtn.addEventListener("click", function () {
        handleRejoin(data.token_label);
      });
      searchResultBox.appendChild(rejoinBtn);
    }

    searchResultBox.classList.remove("hidden");
  }

  function handleActionResponse(data) {
    state = data.state;
    renderState();
    showAlert(data.message, "success");
  }

  function handleRegister(event) {
    event.preventDefault();
    var name = visitorNameInput.value;
    var category = visitorCategorySelect.value;
    postJson("/api/register", { name: name, category: category })
      .then(function (data) {
        handleActionResponse(data);
        renderIssuedToken(data.customer, data.estimated_wait_text);
        visitorNameInput.value = "";
        visitorNameInput.focus();
      })
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function handleCallNext() {
    postJson("/api/call", {})
      .then(handleActionResponse)
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function handleComplete(counterId) {
    postJson("/api/complete", { counter_id: counterId })
      .then(handleActionResponse)
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function handleNoshow(counterId) {
    postJson("/api/noshow", { counter_id: counterId })
      .then(handleActionResponse)
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function handleSearch(event) {
    event.preventDefault();
    var query = searchTokenInput.value.trim();
    if (query === "") {
      showAlert("Please enter a token number like T101.", "error");
      return;
    }
    sendRequest("/api/token?id=" + encodeURIComponent(query))
      .then(function (data) {
        renderSearchResult(data);
      })
      .catch(function (err) {
        searchResultBox.classList.add("hidden");
        showAlert(err.message, "error");
      });
  }

  function handleRejoin(tokenValue) {
    postJson("/api/rejoin", { token: tokenValue })
      .then(function (data) {
        handleActionResponse(data);
        rejoinTokenInput.value = "";
        if (!searchResultBox.classList.contains("hidden")) {
          searchTokenInput.value = data.customer.token_label;
          sendRequest("/api/token?id=" + encodeURIComponent(data.customer.token_label))
            .then(renderSearchResult)
            .catch(function () {});
        }
      })
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  function handleRejoinSubmit(event) {
    event.preventDefault();
    handleRejoin(rejoinTokenInput.value);
  }

  function handleRejoinLast() {
    postJson("/api/rejoin_last", {})
      .then(function (data) {
        handleActionResponse(data);
        if (!searchResultBox.classList.contains("hidden")) {
          sendRequest("/api/token?id=" + encodeURIComponent(searchTokenInput.value.trim()))
            .then(renderSearchResult)
            .catch(function () {});
        }
      })
      .catch(function (err) {
        showAlert(err.message, "error");
      });
  }

  registerForm.addEventListener("submit", handleRegister);
  searchForm.addEventListener("submit", handleSearch);
  rejoinForm.addEventListener("submit", handleRejoinSubmit);
  rejoinLastBtn.addEventListener("click", handleRejoinLast);
  callNextBtn.addEventListener("click", handleCallNext);
  refreshBtn.addEventListener("click", loadState);
  alertClose.addEventListener("click", function () {
    alertBanner.classList.add("hidden");
  });

  loadState();
  setInterval(loadState, 15000);
})();
