#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const { mathjax } = require("mathjax-full/js/mathjax.js");
const { TeX } = require("mathjax-full/js/input/tex.js");
const { MathML } = require("mathjax-full/js/output/mathml.js");
const { liteAdaptor } = require("mathjax-full/js/adaptors/liteAdaptor.js");
const { RegisterHTMLHandler } = require("mathjax-full/js/handlers/html.js");
const { AllPackages } = require("mathjax-full/js/input/tex/AllPackages.js");

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const input = new TeX({ packages: AllPackages });
const output = new MathML();
const document = mathjax.document("", { InputJax: input, OutputJax: output });
let converted = 0;
let failed = 0;

function convert(tex, display, file) {
  try {
    const node = document.convert(tex.trim(), { display });
    const markup = adaptor.outerHTML(node);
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

for (const file of process.argv.slice(2)) {
  let source = fs.readFileSync(file, "utf8");
  const fences = [];
  source = source.replace(/(\x60{3}[\s\S]*?\x60{3}|~~~[\s\S]*?~~~)/g, (fence) => {
    const token = "MATHFENCE" + fences.length + "TOKEN";
    fences.push(fence);
    return token;
  });
  source = source.replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => convert(tex, true, file));
  source = source.replace(/\$(?!\$)([^\n$]+?)\$(?!\$)/g, (_, tex) => convert(tex, false, file));
  source = source.replace(/MATHFENCE(\d+)TOKEN/g, (_, index) => fences[Number(index)]);
  fs.writeFileSync(file, source);
}

console.log("MathML conversion: " + converted + " formulas converted; " + failed + " failed.");
if (failed > 0) process.exit(1);
