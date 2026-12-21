#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const mathjaxInit = require("mathjax").init;

let converted = 0;
let failed = 0;

function convert(MathJax, tex, display, file) {
  try {
    const markup = MathJax.tex2mml(tex.trim(), { display });
    if (!markup.includes("<math") || markup.includes("<merror")) {
      throw new Error("MathJax returned invalid MathML");
    }
    converted += 1;
    return display ? "\n\n" + markup + "\n\n" : markup;
  } catch (error) {
    failed += 1;
    console.error(file + ": MathML conversion failed: " + tex.slice(0, 180) + " (" + error.message + ")");
    return display ? "$$" + tex + "$$" : "$" + tex + "$";
  }
}

mathjaxInit({ loader: { load: ["input/tex"] } }).then((MathJax) => {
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

  console.log("MathML conversion: " + converted + " formulas converted; " + failed + " failed.");
  if (failed > 0) process.exitCode = 1;
}).catch((error) => {
  console.error("MathJax initialization failed:", error);
  process.exitCode = 1;
});
