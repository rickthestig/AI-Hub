// README refresh panel, condensing (hub 1.306.4): the line that says when the next one comes.
const fs=require('fs'),path=require('path'),assert=require('assert');
const src=fs.readFileSync(path.join(__dirname,'..','static','js','readme-refresh.js'),'utf8');
const {readmeCondenseFact,readmeSize}=new Function(src+';return {readmeCondenseFact,readmeSize}')();
const say=(condense,after=20,on=true,version='1.30.0')=>readmeCondenseFact({on,version,settings:{condense_after:after},condense:{least:20480,size:90000,...condense}});
assert.strictEqual(say({versions:3,version:null,due:false}),'condensed after 17 more versions');
assert.strictEqual(say({versions:19,version:'1.11.0',due:false}),'last condensed for 1.11.0, again after 1 more version');
assert.strictEqual(say({versions:25,version:null,due:true}),'the next refresh also condenses it');
assert.strictEqual(say({versions:25,version:null,due:false,size:900}),'condensed once it is longer than 20 KB');
assert.strictEqual(say({versions:25,due:false},0),'');
assert.strictEqual(say({versions:25,due:true},20,false),'');
assert.strictEqual(readmeCondenseFact({on:true,version:'1.0.0',settings:{}}),'');   // an older hub
assert.strictEqual(readmeCondenseFact({on:true,version:'1.30.0',settings:{condense_after:20},condense:{versions:25,due:true},runs:[{state:'refreshing',condense:true}]}),'it is being condensed');   // 1.306.5: not "the next refresh also condenses it"
assert.strictEqual(readmeCondenseFact({on:true,version:'1.30.0',settings:{condense_after:20},condense:{versions:2,due:false},runs:[{state:'done',condense:true}]}),'condensed after 18 more versions');
assert.strictEqual(readmeSize(241088),'235 KB');
console.log('ok');
