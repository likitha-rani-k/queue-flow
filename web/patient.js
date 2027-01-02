(function () {
  var pollTimer = null;
  var currentCode = "";

  var hospitalNameEl = document.getElementById("hospital-name");
  var closingPillEl = document.getElementById("closing-pill");
  var messageBox = document.getElementById("message-box");
  var emergencyWarning = document.getElementById("emergency-warning");

  var registerView = document.getElementById("register-view");
  var registerForm = document.getElementById("register-form");
  var deptSelect = document.getElementById("department-select");
  var priorityCheck = document.getElementById("priority-check");
  var priorityReasonWrap = document.getElementById("priority-reason-wrap");
  var priorityReasonSelect = document.getElementById("priority-reason");
  var emergencyCheck = document.getElementById("emergency-check");

  var statusView = document.getElementById("status-view");
  var calledBanner = document.getElementById("called-banner");
  var calledDoctorText = document.getElementById("called-doctor-text");
  var statusToken = document.getElementById("status-token");
  var statusBadge = document.getElementById("status-badge");
  var statusDept = document.getElementById("status-dept");
  var statusLevel = document.getElementById("status-level");
  var statusAhead = document.getElementById("status-ahead");
  var statusEta = document.getElementById("status-eta");
  var statusNote = document.getElementById("status-note");
  var statusReviewNote = document.getElementById("status-review-note");
  var statusMissNote = document.getElementById("status-miss-note");

  var checkinBox = document.getElementById("checkin-box");
  var checkinForm = document.getElementById("checkin-form");
  var deskCodeInput = document.getElementById("desk-code-input");
  var cancelBtn = document.getElementById("cancel-btn");
  var newTokenBtn = document.getElementById("new-token-btn");

  function showMessage(text, isError) {
    messageBox.textContent = text;
    messageBox.classList.remove("hidden", "alert-success", "alert-error");
    messageBox.classList.add(isError ? "alert-error" : "alert-success");
  }

  function clearMessage() {
    messageBox.classList.add("hidden");
    messageBox.textContent = "";
  }

  function readCodeFromUrl() {
    var params = new URLSearchParams(window.location.search);
    var code = params.get("code");
    return code ? code.trim() : "";
  }

  function setUrlCode(code) {
    var url = new URL(window.location.href);
    if (code) {
      url.searchParams.set("code", code);
    } else {
      url.searchParams.delete("code");
    }
    window.history.replaceState({}, "", url.toString());
  }

  function loadPublicConfig() {
    fetch("/api/public/config")
      .then(function (res) { return res.json(); })
      .then(function (data) {
        hospitalNameEl.textContent = data.hospital_name || "Hospital OPD";
        closingPillEl.textContent = data.day_closed
          ? "OPD Closed"
          : "Closes " + data.closing_time;

        deptSelect.textContent = "";
        for (var i = 0; i < data.departments.length; i++) {
          var d = data.departments[i];
          var opt = document.createElement("option");
          opt.value = d.code;
          opt.textContent = d.name + " (" + d.code + ")" + (d.has_on_duty_doctor ? "" : " - No doctor on duty");
          deptSelect.appendChild(opt);
        }

        priorityReasonSelect.textContent = "";
        for (var j = 0; j < data.priority_reasons.length; j++) {
          var r = data.priority_reasons[j];
          var rOpt = document.createElement("option");
          rOpt.value = r.value;
          rOpt.textContent = r.label;
          priorityReasonSelect.appendChild(rOpt);
        }
      })
      .catch(function () {
        showMessage("Could not load OPD settings from the server.", true);
      });
  }

  function renderStatus(data) {
    registerView.classList.add("hidden");
    statusView.classList.remove("hidden");

    statusToken.textContent = data.token;
    statusDept.textContent = data.department_name + " (" + data.department_code + ")";
    statusLevel.textContent = "Level " + data.level + " (" + data.level_name + ")";
    statusBadge.textContent = data.status;

    statusBadge.className = "badge";
    if (data.status === "CALLED" || data.status === "IN_CONSULT") {
      statusBadge.classList.add("b-ok");
    } else if (data.status === "MISSED" || data.status === "CANCELLED" || data.status === "EXPIRED") {
      statusBadge.classList.add("b-err");
    } else if (data.status === "AT_LAB") {
      statusBadge.classList.add("b-warn");
    } else {
      statusBadge.classList.add("b-l4");
    }

    if (data.status === "CALLED") {
      calledBanner.classList.remove("hidden");
      calledDoctorText.textContent = data.doctor_label
        ? "Please go to " + data.doctor_label + " immediately."
        : "Please go to the consultation room immediately.";
    } else {
      calledBanner.classList.add("hidden");
    }

    if (data.emergency_flag) {
      emergencyWarning.classList.remove("hidden");
      emergencyWarning.textContent = data.emergency_message || "Go to the emergency desk now";
    } else {
      emergencyWarning.classList.add("hidden");
    }

    statusAhead.textContent = (data.people_ahead === null || data.people_ahead === undefined)
      ? "--"
      : String(data.people_ahead);
    statusEta.textContent = data.estimated_wait_text || "--";
    statusNote.textContent = data.estimated_wait_text ? (data.estimate_note || "") : "";

    if (data.in_review_queue) {
      statusReviewNote.classList.remove("hidden");
    } else {
      statusReviewNote.classList.add("hidden");
    }

    if (data.miss_count > 0) {
      statusMissNote.classList.remove("hidden");
      statusMissNote.textContent = "Missed calls: " + data.miss_count + " / 2 (token expires after 2 misses).";
    } else {
      statusMissNote.classList.add("hidden");
    }

    if (data.can_check_in) {
      checkinBox.classList.remove("hidden");
    } else {
      checkinBox.classList.add("hidden");
    }

    if (data.can_cancel) {
      cancelBtn.classList.remove("hidden");
    } else {
      cancelBtn.classList.add("hidden");
    }
  }

  function pollStatus() {
    if (!currentCode) {
      return;
    }
    fetch("/api/patient/status?code=" + encodeURIComponent(currentCode))
      .then(function (res) {
        return res.json().then(function (body) { return { ok: res.ok, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          showMessage(result.body.error || "Invalid status link.", true);
          stopPolling();
          return;
        }
        renderStatus(result.body);
      })
      .catch(function () {
        showMessage("Connection lost while refreshing token status.", true);
      });
  }

  function startPolling() {
    stopPolling();
    pollStatus();
    pollTimer = window.setInterval(pollStatus, 5000);
  }

  function stopPolling() {
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  priorityCheck.addEventListener("change", function () {
    if (priorityCheck.checked) {
      priorityReasonWrap.classList.remove("hidden");
    } else {
      priorityReasonWrap.classList.add("hidden");
    }
  });

  emergencyCheck.addEventListener("change", function () {
    if (emergencyCheck.checked) {
      emergencyWarning.classList.remove("hidden");
      emergencyWarning.textContent = "Go to the emergency desk now. Submitting will flag your token for staff.";
    } else {
      emergencyWarning.classList.add("hidden");
    }
  });

  registerForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearMessage();

    var payload = {
      name: document.getElementById("patient-name").value.trim(),
      phone: document.getElementById("patient-phone").value.trim(),
      department_code: deptSelect.value,
      declared_priority: priorityCheck.checked,
      priority_reason: priorityCheck.checked ? priorityReasonSelect.value : "",
      emergency_flag: emergencyCheck.checked,
    };

    fetch("/api/patient/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then(function (res) {
        return res.json().then(function (body) { return { ok: res.ok, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          showMessage(result.body.error || "Could not register.", true);
          return;
        }
        currentCode = result.body.secret_code;
        setUrlCode(currentCode);
        showMessage("Token issued: " + result.body.token + ". Check in when you reach the hospital.", false);
        renderStatus(result.body.status);
        startPolling();
      })
      .catch(function () {
        showMessage("Network error while registering.", true);
      });
  });

  checkinForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearMessage();
    fetch("/api/patient/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code: currentCode,
        desk_code: deskCodeInput.value.trim(),
      }),
    })
      .then(function (res) {
        return res.json().then(function (body) { return { ok: res.ok, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          showMessage(result.body.error || "Check-in failed.", true);
          return;
        }
        deskCodeInput.value = "";
        showMessage(result.body.message || "Checked in.", false);
        renderStatus(result.body.status);
      })
      .catch(function () {
        showMessage("Network error during check-in.", true);
      });
  });

  cancelBtn.addEventListener("click", function () {
    clearMessage();
    fetch("/api/patient/cancel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: currentCode }),
    })
      .then(function (res) {
        return res.json().then(function (body) { return { ok: res.ok, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          showMessage(result.body.error || "Cancel failed.", true);
          return;
        }
        showMessage(result.body.message || "Token cancelled.", false);
        renderStatus(result.body.status);
      })
      .catch(function () {
        showMessage("Network error while cancelling.", true);
      });
  });

  newTokenBtn.addEventListener("click", function () {
    stopPolling();
    currentCode = "";
    setUrlCode("");
    clearMessage();
    emergencyWarning.classList.add("hidden");
    statusView.classList.add("hidden");
    registerView.classList.remove("hidden");
    registerForm.reset();
    priorityReasonWrap.classList.add("hidden");
  });

  loadPublicConfig();
  currentCode = readCodeFromUrl();
  if (currentCode) {
    startPolling();
  }
})();
