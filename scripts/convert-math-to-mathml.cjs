#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const mathjaxInit = require("mathjax").init;
let converted = 0;
let failed = 0;
let sequence = 1;

function escapeXml(value) {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function convert(MathJax, tex, display, file) {
  try {
    const node = MathJax.tex2svg(tex.trim(), { display });
    const rendered = MathJax.startup.adaptor.outerHTML(node);
    const match = rendered.match(/<svg\b[\s\S]*?<\/svg>/);
    if (!match) throw new Error("MathJax did not return an SVG image");
    const mathDirectory = path.join(path.dirname(file), "math");
    fs.mkdirSync(mathDirectory, { recursive: true });
    const filename = "formula-" + String(sequence++).padStart(4, "0") + ".svg";
    const title = escapeXml(tex.replace(/\s+/g, " ").trim());
    const svg = match[0].replace(/(<svg\b[^>]*>)/, "$1<title>" + title + "</title>");
    fs.writeFileSync(path.join(mathDirectory, filename), svg, "utf8");
    converted += 1;
    const image = "![Mathematical expression](math/" + filename + ")";
    return display ? "\n\n" + image + "\n\n" : image;
  } catch (error) {
    failed += 1;
    console.error(file + ": SVG equation conversion failed: " + tex.slice(0, 180) + " (" + error.message + ")");
    return display ? "$$" + tex + "$$" : "$" + tex + "$";
  }
}
mathjaxInit({ loader: { load: ["input/tex", "output/svg"] } }).then((MathJax) => {
  for (const file of process.argv.slice(2)) {
    let source = fs.readFileSync(file, "utf8");
    const fences = [];
    source = source.replace(/(\x60{3}[\s\S]*?\x60{3}|~~~[\s\S]*?~~~)/g, (fence) => {
      const token = "MATHFENCE" + fences.length + "TOKEN";
      fences.push(fence);
      return token;
    });
    source = source.replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => convert(MathJax, tex, true, file));
    source = source.replace(/\$(?!\$)([^\n$]+?)\$(?!\$)/g, (_, tex) => convert(MathJax, tex, false, file));
    source = source.replace(/MATHFENCE(\d+)TOKEN/g, (_, index) => fences[Number(index)]);
    fs.writeFileSync(file, source);
  }
  console.log("SVG equation conversion: " + converted + " formulas converted; " + failed + " failed.");
  if (failed > 0) process.exitCode = 1;
}).catch((error) => {
  console.error("MathJax initialization failed:", error);
  process.exitCode = 1;
});
