const choices = document.querySelector(".choices");
const buttons = choices.querySelectorAll("button");

function showScreenshot(selected) {
  for (const button of buttons) {
    button.setAttribute("aria-pressed", String(button === selected));
    document.getElementById(button.getAttribute("aria-controls")).hidden = button !== selected;
  }
}

for (const button of buttons) {
  button.addEventListener("click", () => showScreenshot(button));
}
showScreenshot(buttons[0]);
choices.hidden = false;
