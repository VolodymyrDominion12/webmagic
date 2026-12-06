(function () {
  function syncUtmFields() {
    var params = new URLSearchParams(window.location.search);
    var keys = ["utm_source", "utm_medium", "utm_campaign", "utm_term"];
    document.querySelectorAll("form[data-lead-form]").forEach(function (form) {
      keys.forEach(function (k) {
        var input = form.querySelector('input[name="' + k + '"]');
        if (input && params.get(k)) input.value = params.get(k);
      });
      var refInput = form.querySelector('input[name="referrer"]');
      if (refInput && document.referrer) refInput.value = document.referrer;
    });
  }

  document.addEventListener("click", function (ev) {
    var trigger = ev.target.closest("[data-prefill-site], [data-select-package]");
    if (!trigger) return;
    var form = document.querySelector("form[data-lead-form]");
    if (!form) return;

    var siteVal = trigger.getAttribute("data-prefill-site");
    if (siteVal) {
      var siteInput = form.querySelector('input[name="site_url"]');
      if (siteInput) siteInput.value = siteVal;
    }
    var auditVal = trigger.getAttribute("data-prefill-audit");
    if (auditVal) {
      var auditInput = form.querySelector('input[name="audit_run_id"]');
      if (auditInput) auditInput.value = auditVal;
    }
    var pkgVal = trigger.getAttribute("data-select-package");
    if (pkgVal) {
      var pkgInput = form.querySelector('input[name="selected_package"]');
      if (pkgInput) pkgInput.value = pkgVal;
    }
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", syncUtmFields);
  } else {
    syncUtmFields();
  }
})();
