"use strict";

// The airborne silhouette from Raven.swift. Use the same clock across progress redraws.
const flight = "M 512.0 406.3 C 507.0 417.5, 502.1 432.9, 498.4 451.1 C 487.2 458.1, 479.8 470.7, 479.8 486.1 C 479.8 502.9, 486.0 514.1, 490.9 523.9 C 494.6 542.1, 493.4 567.3, 490.9 588.3 C 461.2 553.3, 425.2 502.9, 399.2 452.5 C 383.8 424.6, 359.9 418.6, 363.0 413.5 C 355.6 425.7, 371.5 455.4, 381.4 473.3 C 360.7 435.9, 335.5 427.4, 338.6 422.4 C 331.3 434.6, 350.4 470.3, 360.3 488.1 C 343.2 457.2, 320.3 453.0, 323.5 448.0 C 316.1 460.1, 326.1 479.2, 335.9 497.0 C 380.6 563.1, 430.2 626.1, 486.0 673.7 C 487.2 689.1, 486.0 703.1, 484.7 717.1 C 478.5 738.1, 471.1 760.5, 464.9 784.3 L 512.0 813.7 L 559.1 784.3 C 552.9 760.5, 545.5 738.1, 539.3 717.1 C 538.0 703.1, 536.8 689.1, 538.0 673.7 C 593.8 626.1, 643.4 563.1, 688.1 497.0 C 697.9 479.2, 707.9 460.1, 700.5 448.0 C 703.7 453.0, 680.8 457.2, 663.7 488.1 C 673.6 470.3, 692.7 434.6, 685.4 422.4 C 688.5 427.4, 663.3 435.9, 642.6 473.3 C 652.5 455.4, 668.4 425.7, 661.0 413.5 C 664.1 418.6, 640.2 424.6, 624.8 452.5 C 598.8 502.9, 562.8 553.3, 533.1 588.3 C 530.6 567.3, 529.4 542.1, 533.1 523.9 C 538.0 514.1, 544.2 502.9, 544.2 486.1 C 544.2 470.7, 536.8 458.1, 525.6 451.1 C 521.9 432.9, 517.0 417.5, 512.0 406.3 Z";
const guardian = "M0 6L3 3Q6 -2 10 4Q13 8 18 9L25 14L21 14L27 17Q18 17 13 15L13 20H12V15L10 14V20H9V13Q6 11 4 6ZM5 4a1 1 0 1 0 2 0a1 1 0 1 0 -2 0";

let ravenSince = 0;
function placeRaven(main) {
  const mark = main.querySelector(".mark");
  const bar = ["running", "comparing"].includes(S.screen) && main.querySelector(".meter:not(.wait)");
  const orbit = ["reading", "welcome"].includes(S.screen);
  if (!bar && (!mark || !(orbit || ["home", "card", "done"].includes(S.screen)))) return;
  if (drawn !== S.screen) ravenSince = performance.now();
  const elapsed = (performance.now() - ravenSince) / 1000;
  const bird = icon("card");
  bird.setAttribute("class", "raven");
  bird.setAttribute("viewBox", orbit || bar ? "300 400 424 424" : "0 0 28 20");
  bird.firstChild.setAttribute("d", orbit || bar ? flight : guardian);
  const perch = h(".perch", { class: bar ? "along" : orbit ? "orbit" : "rest" }, bird);
  if (bar) {
    bar.classList.add("flying");
    perch.style.left = bar.firstChild.style.width;
    bar.append(perch);
  } else {
    mark.classList.add("stage");
    if (S.screen === "welcome") perch.classList.add("welcome");
    if (S.screen === "done" && S.safe?.safe && elapsed < 3.5) {
      const pair = bird.cloneNode(true);
      pair.classList.add("companion");
      perch.append(pair);
    }
    mark.append(perch);
  }
  for (const part of [perch, ...perch.children]) part.style.animationDelay = "-" + elapsed + "s";
}
