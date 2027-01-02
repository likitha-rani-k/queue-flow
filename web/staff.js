(function () {
  var staffPin = "";
  var lastState = null;
  var activeDeptCode = "";
  var pollTimer = null;

  var msgEl = document.getElementById("staff-message");
  var pinGate = document.getElementById("pin-gate");
  var pinForm = document.getElementById("pin-form");
  var pinInput = document.getElementById("staff-pin-input");
  var appEl = document.getElementById("staff-app");

  var hospitalEl = document.getElementById("staff-hospital-name");
  var dateSubEl = document.getElementById("staff-date-sub");
  var deskCodePill = document.getElementById("desk-code-pill");
  var closingPill = document.getElementById("staff-closing-pill");
  var refreshBtn = document.getElementById("refresh-btn");
  var closeDayBtn = document.getElementById("close-day-btn");

  var flaggedSection = document.getElementById("flagged-section");
  var flaggedList = document.getElementById("flagged-list");
  var srDeptSelect = document.getElementById("sr-dept");
  var staffRegForm = document.getElementById("staff-reg-form");

  var deskTokenInput = document.getElementById("desk-token-input");
  var deskLevelSelect = document.getElementById("desk-level-select");

  var deptTabs = document.getElementById("dept-tabs");
  var deptMeta = document.getElementById("dept-meta");
  var doctorsGrid = document.getElementById("doctors-grid");
  var deptQueues = document.getElementById("dept-queues");
  var pendingTbody = document.getElementById("pending-tbody");
  var rejoinLastBtn = document.getElementById("rejoin-last-btn");

  function showMessage(text, isError) {
    msgEl.textContent = text;
    msgEl.classList.remove("hidden", "alert-success", "alert-error");
    msgEl.classList.add(isError ? "alert-error" : "alert-success");
  }

  function staffFetch(path, options) {
    var opts = options || {};
    opts.headers = opts.headers || {};
    opts.headers["X-Staff-Pin"] = staffPin;
    if (opts.body) {
      opts.headers["Content-Type"] = "application/json";
    }
    return fetch(path, opts).then(function (res) {
      return res.json().then(function (body) {
        return { ok: res.ok, status: res.status, body: body };
      });
    });
  }

  function runAction(path, payload) {
    staffFetch(path, { method: "POST", body: JSON.stringify(payload) })
      .then(function (result) {
        if (!result.ok) {
          showMessage(result.body.error || "Action failed.", true);
          return;
        }
        showMessage(result.body.message || "Done.", false);
        if (result.body.state) {
          renderState(result.body.state);
        }
      })
      .catch(function () {
        showMessage("Network error calling " + path, true);
      });
  }

  function makeChip(p) {
    var chip = document.createElement("span");
    chip.className = "chip" + (p.emergency_flag ? " flagged" : "");
    var tok = document.createElement("span");
    tok.className = "mono";
    tok.textContent = p.token;
    chip.appendChild(tok);

    var info = document.createElement("span");
    info.textContent = p.name + " (" + p.wait_minutes_elapsed + "m" + (p.emergency_flag ? " FLAG!" : "") + ")";
    chip.appendChild(info);

    chip.title = "Click to fill token in Desk Actions";
    chip.style.cursor = "pointer";
    chip.addEventListener("click", function () {
      deskTokenInput.value = p.token;
    });
    return chip;
  }

  function makeButton(label, cls, onClick) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm " + cls;
    btn.textContent = label;
    btn.addEventListener("click", onClick);
    return btn;
  }

  function findActiveDept(state) {
    for (var i = 0; i < state.departments.length; i++) {
      if (state.departments[i].code === activeDeptCode) {
        return state.departments[i];
      }
    }
    if (state.departments.length > 0) {
      activeDeptCode = state.departments[0].code;
      return state.departments[0];
    }
    return null;
  }

  function renderDoctors(state, dept) {
    doctorsGrid.textContent = "";
    for (var i = 0; i < dept.doctors.length; i++) {
      (function (doc) {
        var card = document.createElement("div");
        card.className = "doctor-card" + (doc.current_patient ? " busy" : "");

        var titleRow = document.createElement("div");
        titleRow.className = "row";
        titleRow.style.justifyContent = "space-between";
        titleRow.style.alignItems = "center";

        var nameEl = document.createElement("strong");
        nameEl.textContent = doc.name;
        titleRow.appendChild(nameEl);

        var statusBadge = document.createElement("span");
        statusBadge.className = "badge " + (doc.status === "ON_DUTY" ? "b-ok" : (doc.status === "ON_BREAK" ? "b-warn" : "b-l4"));
        statusBadge.textContent = doc.status;
        titleRow.appendChild(statusBadge);
        card.appendChild(titleRow);

        var stats = document.createElement("div");
        stats.className = "note";
        stats.textContent = "Served: " + doc.served_count + " | Avg: " + doc.avg_consult_minutes + " min";
        card.appendChild(stats);

        var curBox = document.createElement("div");
        if (doc.current_patient) {
          var p = doc.current_patient;
          curBox.textContent = "";
          var tok = document.createElement("div");
          tok.className = "mono";
          tok.textContent = p.token + " - " + p.name + " [" + p.status + "]";
          curBox.appendChild(tok);
          var sub = document.createElement("div");
          sub.className = "note";
          sub.textContent = "Level " + p.level + " (" + p.level_name + ")" + (p.emergency_flag ? " | EMERGENCY FLAG" : "");
          curBox.appendChild(sub);
        } else {
          curBox.className = "note";
          curBox.textContent = "Idle — ready to call next patient.";
        }
        card.appendChild(curBox);

        var actions = document.createElement("div");
        actions.className = "row";
        if (!doc.current_patient && doc.status === "ON_DUTY") {
          actions.appendChild(makeButton("Call Next", "btn-primary", function () {
            runAction("/api/staff/call", { department_code: dept.code, doctor_id: doc.id });
          }));
        }
        if (doc.current_patient && doc.current_patient.status === "CALLED") {
          actions.appendChild(makeButton("Start", "btn-success", function () {
            runAction("/api/staff/start", { doctor_id: doc.id });
          }));
          actions.appendChild(makeButton("Missed", "btn-danger", function () {
            runAction("/api/staff/missed", { doctor_id: doc.id });
          }));
          actions.appendChild(makeButton("Hand Back", "btn-outline", function () {
            runAction("/api/staff/hand_back", { doctor_id: doc.id });
          }));
        }
        if (doc.current_patient && doc.current_patient.status === "IN_CONSULT") {
          actions.appendChild(makeButton("Done", "btn-success", function () {
            runAction("/api/staff/done", { doctor_id: doc.id });
          }));
          actions.appendChild(makeButton("Send to Lab", "btn-warning", function () {
            runAction("/api/staff/lab", { doctor_id: doc.id });
          }));
          actions.appendChild(makeButton("Hand Back", "btn-outline", function () {
            runAction("/api/staff/hand_back", { doctor_id: doc.id });
          }));

          var refSelect = document.createElement("select");
          refSelect.style.width = "auto";
          refSelect.style.padding = "5px 8px";
          for (var dIdx = 0; dIdx < state.departments.length; dIdx++) {
            if (state.departments[dIdx].code !== dept.code) {
              var opt = document.createElement("option");
              opt.value = state.departments[dIdx].code;
              opt.textContent = "To " + state.departments[dIdx].code;
              refSelect.appendChild(opt);
            }
          }
          actions.appendChild(refSelect);
          actions.appendChild(makeButton("Refer", "btn-outline", function () {
            runAction("/api/staff/refer", { doctor_id: doc.id, target_department: refSelect.value });
          }));
        }

        if (!doc.current_patient) {
          if (doc.status === "ON_DUTY") {
            actions.appendChild(makeButton("Break 15m", "btn-warning", function () {
              runAction("/api/staff/doctor_status", { doctor_id: doc.id, status: "ON_BREAK", return_minutes: 15 });
            }));
            actions.appendChild(makeButton("Off Duty", "btn-outline", function () {
              runAction("/api/staff/doctor_status", { doctor_id: doc.id, status: "OFF_DUTY" });
            }));
          } else {
            actions.appendChild(makeButton("On Duty", "btn-success", function () {
              runAction("/api/staff/doctor_status", { doctor_id: doc.id, status: "ON_DUTY" });
            }));
          }
        }
        card.appendChild(actions);

        if (doc.durations.length > 0) {
          var recentNote = document.createElement("div");
          recentNote.className = "note";
          recentNote.textContent = "Recent consults (min): " + doc.durations.join(", ");
          card.appendChild(recentNote);
        }

        doctorsGrid.appendChild(card);
      })(dept.doctors[i]);
    }
  }

  function renderQueues(dept) {
    deptQueues.textContent = "";
    for (var i = 0; i < dept.queues.length; i++) {
      var q = dept.queues[i];
      var row = document.createElement("div");
      var head = document.createElement("div");
      head.className = "note";
      head.style.marginBottom = "4px";
      head.textContent = "Level " + q.level + " — " + q.label + " (" + q.size + " waiting)";
      row.appendChild(head);

      var strip = document.createElement("div");
      strip.className = "queue-strip";
      if (q.items.length === 0) {
        var empty = document.createElement("span");
        empty.className = "note";
        empty.textContent = "Empty";
        strip.appendChild(empty);
      } else {
        for (var j = 0; j < q.items.length; j++) {
          strip.appendChild(makeChip(q.items[j]));
        }
      }
      row.appendChild(strip);
      deptQueues.appendChild(row);
    }

    var revRow = document.createElement("div");
    var revHead = document.createElement("div");
    revHead.className = "note";
    revHead.style.marginBottom = "4px";
    revHead.textContent = "Lab Report-Review Queue (" + dept.review_queue.length + " waiting)";
    revRow.appendChild(revHead);
    var revStrip = document.createElement("div");
    revStrip.className = "queue-strip";
    if (dept.review_queue.length === 0) {
      var revEmpty = document.createElement("span");
      revEmpty.className = "note";
      revEmpty.textContent = "Empty";
      revStrip.appendChild(revEmpty);
    } else {
      for (var k = 0; k < dept.review_queue.length; k++) {
        revStrip.appendChild(makeChip(dept.review_queue[k]));
      }
    }
    revRow.appendChild(revStrip);
    deptQueues.appendChild(revRow);
  }

  function renderPendingTable(state) {
    pendingTbody.textContent = "";
    var rows = [];
    var i;
    for (i = 0; i < state.registered_waiting_checkin.length; i++) {
      rows.push(state.registered_waiting_checkin[i]);
    }
    for (i = 0; i < state.at_lab.length; i++) {
      rows.push(state.at_lab[i]);
    }
    for (i = 0; i < state.missed_patients.length; i++) {
      rows.push(state.missed_patients[i]);
    }

    if (rows.length === 0) {
      var trEmpty = document.createElement("tr");
      var tdEmpty = document.createElement("td");
      tdEmpty.colSpan = 5;
      tdEmpty.className = "note";
      tdEmpty.textContent = "No patients waiting for check-in, lab return, or rejoin.";
      trEmpty.appendChild(tdEmpty);
      pendingTbody.appendChild(trEmpty);
      return;
    }

    for (i = 0; i < rows.length; i++) {
      (function (p) {
        var tr = document.createElement("tr");
        var td1 = document.createElement("td"); td1.className = "mono"; td1.textContent = p.token;
        var td2 = document.createElement("td"); td2.textContent = p.name;
        var td3 = document.createElement("td"); td3.textContent = p.department_code;
        var td4 = document.createElement("td"); td4.textContent = p.status;
        var td5 = document.createElement("td");

        if (p.status === "REGISTERED") {
          td5.appendChild(makeButton("Arrived", "btn-success", function () {
            runAction("/api/staff/arrived", { token: p.token });
          }));
        } else if (p.status === "AT_LAB") {
          td5.appendChild(makeButton("Lab Return", "btn-primary", function () {
            runAction("/api/staff/lab_return", { token: p.token });
          }));
        } else if (p.status === "MISSED") {
          td5.appendChild(makeButton("Rejoin", "btn-warning", function () {
            runAction("/api/staff/rejoin", { token: p.token });
          }));
        }

        tr.appendChild(td1);
        tr.appendChild(td2);
        tr.appendChild(td3);
        tr.appendChild(td4);
        tr.appendChild(td5);
        pendingTbody.appendChild(tr);
      })(rows[i]);
    }
  }

  function renderState(state) {
    lastState = state;
    hospitalEl.textContent = state.hospital_name + " — Staff";
    dateSubEl.textContent = "Service date: " + state.service_date + " | Aging: Priority " +
      state.aging_minutes.priority + "m, Normal " + state.aging_minutes.normal +
      "m | Grace: " + state.call_grace_minutes + "m";
    deskCodePill.textContent = state.desk_code;
    closingPill.textContent = state.day_closed ? "Day Closed" : "Closes " + state.closing_time;

    if (srDeptSelect.options.length === 0) {
      for (var d = 0; d < state.departments.length; d++) {
        var opt = document.createElement("option");
        opt.value = state.departments[d].code;
        opt.textContent = state.departments[d].name + " (" + state.departments[d].code + ")";
        srDeptSelect.appendChild(opt);
      }
    }

    if (state.flagged_emergency.length > 0) {
      flaggedSection.classList.remove("hidden");
      flaggedList.textContent = "";
      for (var f = 0; f < state.flagged_emergency.length; f++) {
        flaggedList.appendChild(makeChip(state.flagged_emergency[f]));
      }
    } else {
      flaggedSection.classList.add("hidden");
    }

    deptTabs.textContent = "";
    for (var i = 0; i < state.departments.length; i++) {
      (function (d) {
        var tab = document.createElement("button");
        tab.type = "button";
        tab.className = "tab-btn" + (d.code === activeDeptCode || (!activeDeptCode && i === 0) ? " active" : "");
        tab.textContent = d.name + " (" + d.code + ")";
        tab.addEventListener("click", function () {
          activeDeptCode = d.code;
          renderState(lastState);
        });
        deptTabs.appendChild(tab);
      })(state.departments[i]);
    }

    var dept = findActiveDept(state);
    if (dept) {
      deptMeta.textContent = "New calls since last review: " + dept.new_since_review +
        " | Previous call was aging override: " + (dept.last_was_aging_override ? "Yes" : "No");
      renderDoctors(state, dept);
      renderQueues(dept);
    }
    renderPendingTable(state);
  }

  function loadState() {
    staffFetch("/api/staff/state")
      .then(function (result) {
        if (result.status === 401) {
          showMessage("Invalid staff PIN.", true);
          return;
        }
        if (!result.ok) {
          showMessage(result.body.error || "Could not load state.", true);
          return;
        }
        pinGate.classList.add("hidden");
        appEl.classList.remove("hidden");
        refreshBtn.classList.remove("hidden");
        closeDayBtn.classList.remove("hidden");
        renderState(result.body);
      })
      .catch(function () {
        showMessage("Network error loading staff console.", true);
      });
  }

  pinForm.addEventListener("submit", function (event) {
    event.preventDefault();
    staffPin = pinInput.value.trim();
    loadState();
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
    }
    pollTimer = window.setInterval(loadState, 5000);
  });

  refreshBtn.addEventListener("click", loadState);

  closeDayBtn.addEventListener("click", function () {
    if (!window.confirm("Close OPD day and expire all remaining active tokens?")) {
      return;
    }
    runAction("/api/staff/close_day", {});
  });

  staffRegForm.addEventListener("submit", function (event) {
    event.preventDefault();
    runAction("/api/staff/register", {
      name: document.getElementById("sr-name").value.trim(),
      phone: document.getElementById("sr-phone").value.trim(),
      department_code: srDeptSelect.value,
      level: parseInt(document.getElementById("sr-level").value, 10),
      mark_arrived: document.getElementById("sr-arrived").checked,
    });
    staffRegForm.reset();
  });

  document.getElementById("btn-arrived").addEventListener("click", function () {
    runAction("/api/staff/arrived", { token: deskTokenInput.value.trim() });
  });
  document.getElementById("btn-change-level").addEventListener("click", function () {
    runAction("/api/staff/level", {
      token: deskTokenInput.value.trim(),
      level: parseInt(deskLevelSelect.value, 10),
    });
  });
  document.getElementById("btn-verify-yes").addEventListener("click", function () {
    runAction("/api/staff/verify", { token: deskTokenInput.value.trim(), approved: true });
  });
  document.getElementById("btn-verify-no").addEventListener("click", function () {
    runAction("/api/staff/verify", { token: deskTokenInput.value.trim(), approved: false });
  });
  document.getElementById("btn-lab-return").addEventListener("click", function () {
    runAction("/api/staff/lab_return", { token: deskTokenInput.value.trim() });
  });
  document.getElementById("btn-rejoin").addEventListener("click", function () {
    runAction("/api/staff/rejoin", { token: deskTokenInput.value.trim() });
  });
  document.getElementById("btn-cancel").addEventListener("click", function () {
    runAction("/api/staff/cancel", { token: deskTokenInput.value.trim() });
  });
  rejoinLastBtn.addEventListener("click", function () {
    runAction("/api/staff/rejoin_last", { department_code: activeDeptCode });
  });
})();
