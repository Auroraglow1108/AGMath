'use strict';
// Local-only TeX -> self-contained SVG. No browser, CDN or network loader.
const {mathjax}=require('mathjax-full/js/mathjax.js');
const {TeX}=require('mathjax-full/js/input/tex.js');
const {SVG}=require('mathjax-full/js/output/svg.js');
const {SVGWrapperFactory}=require('mathjax-full/js/output/svg/WrapperFactory.js');
const {SVGmtable}=require('mathjax-full/js/output/svg/Wrappers/mtable.js');
const {liteAdaptor}=require('mathjax-full/js/adaptors/liteAdaptor.js');
const {RegisterHTMLHandler}=require('mathjax-full/js/handlers/html.js');
const {AllPackages}=require('mathjax-full/js/input/tex/AllPackages.js');
const fs=require('fs');
const adaptor=liteAdaptor();
RegisterHTMLHandler(adaptor);

// MathJax normally gives numbered displays a browser-sized viewport. The local
// rasterizer needs a fixed viewBox around both the equation and its number.
class StandaloneEquationTable extends SVGmtable {
 getPercentageWidth() {
  super.getPercentageWidth();
  if(this.hasLabels&&this.isTop)this.bbox.pwidth='';
 }

 topTable(table,labels,side) {
  const {w,L,R}=this.getBBox();
  const labelWidth=this.getTableData().L;
  const offset=side==='left'?-L:w+R-labelWidth;
  this.adaptor.setAttribute(labels,'transform',`translate(${this.fixed(offset)},0)`);
  this.adaptor.append(table,labels);
 }
}

function render(input) {
 if(typeof input.formula!=='string'||input.formula.length>8000)throw Error('Invalid formula length');
 const tex=new TeX({packages:[...AllPackages,...(input.basic?[]:['physics'])].filter(p=>!['noerrors','noundefined','html','setoptions','newcommand'].includes(p)),macros:{oiint:'\\mathop{\\unicode{x222F}}\\nolimits',oiiint:'\\mathop{\\unicode{x2230}}\\nolimits',ohm:'\\Omega',micro:'\\unicode{x00B5}',angstrom:'\\unicode{x212B}'},maxBuffer:16000,maxMacros:1000,formatError:(_jax,error)=>{throw error;}});
 const wrapperFactory=new SVGWrapperFactory();
 wrapperFactory.setNodeClass('mtable',StandaloneEquationTable);
 const document=mathjax.document('',{InputJax:tex,OutputJax:new SVG({fontCache:'none',wrapperFactory})});
 const node=document.convert(input.formula,{display:true,em:17,ex:8.5,containerWidth:660});
 const root=adaptor.firstChild(node);
 const view=adaptor.getAttribute(root,'viewBox');
 const bounds=(view||'').trim().split(/\s+/).map(Number);
 if(bounds.length!==4||!bounds.every(Number.isFinite)||bounds[2]<=0||bounds[3]<=0)throw Error('No SVG bounds');
 adaptor.setAttribute(root,'width',`${Math.max(2,bounds[2]*.017)}px`);
 adaptor.setAttribute(root,'height',`${Math.max(2,bounds[3]*.017)}px`);
 let svg=adaptor.outerHTML(root);
 if(/data-mjx-error|<merror/.test(svg))throw Error('Unsupported formula');
 svg=svg.replace(/currentColor/g,/^#[0-9a-f]{6}$/i.test(input.color)?input.color:'#17202b');
 svg=svg.replace(/font-family="[^"]*"/g,'font-family="Noto Sans Math,Noto Sans Symbols2,Microsoft YaHei UI"');
 return {svg};
}

function reply(line) {
 try {
  return render(JSON.parse(line));
 } catch(error) {
  return {error:String(error.message||error)};
 }
}

if(process.argv.includes('--stream')){
 const readline=require('readline');
 const lines=readline.createInterface({input:process.stdin,crlfDelay:Infinity});
 lines.on('line',line=>process.stdout.write(JSON.stringify(reply(line))+'\n'));
}else{
 const result=reply(fs.readFileSync(0,'utf8'));
 process.stdout.write(JSON.stringify(result));
 if(result.error)process.exitCode=1;
}
