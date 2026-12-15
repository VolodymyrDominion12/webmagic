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
    var mobileNav = document.getElementById("mobile-nav");
    if (mobileNav && mobileNav.open) {
      if (ev.target.closest(".mobile-nav-panel a") || !ev.target.closest("#mobile-nav")) {
        mobileNav.open = false;
      }
    }

    var trigger = ev.target.closest("[data-prefill-site], [data-select-package]");
    if (!trigger) return;
    var form = document.querySelector("form[data-lead-form]");
    if (!form) return;

    var siteVal = trigger.getAttribute("data-prefill-site");
    if (siteVal) {
      var extraDetails = document.getElementById("cta-extra-details");
      if (extraDetails) extraDetails.open = true;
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
      var pill = document.getElementById("selected-package-pill");
      var pillName = document.getElementById("selected-package-name");
      if (pill && pillName) {
        pillName.textContent = pkgVal;
        pill.hidden = false;
      }
    }
  });

  document.addEventListener("htmx:afterSwap", function (ev) {
    if (ev.target && ev.target.id === "lead-form-wrap") {
      var pill = document.getElementById("selected-package-pill");
      if (pill) pill.hidden = true;
    }
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      var mobileNav = document.getElementById("mobile-nav");
      if (mobileNav && mobileNav.open) mobileNav.open = false;
    }
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", syncUtmFields);
  } else {
    syncUtmFields();
  }
})();
