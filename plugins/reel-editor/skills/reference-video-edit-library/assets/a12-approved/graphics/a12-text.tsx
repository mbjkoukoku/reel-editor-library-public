import React from 'react';
import {AbsoluteFill} from 'remotion';
export default function A12Text({item}) {
 const p=item.props;
 const vertical=p.vertical;
 const lines=p.text.split('\n');
 const shadow=`0px 2px ${p.shadowBlur}px #000, 0px 2px 4px #000, 1px 0px 2px #000, -1px 0px 2px #000`;
 return <AbsoluteFill style={{backgroundColor:'transparent',color:p.color,fontFamily:p.font,fontWeight:900}}>
  <div style={{position:'absolute',left:0,top:p.centerY-720,width:1080,height:1440,display:'flex',alignItems:'center',justifyContent:'center'}}>
   {vertical ? <div style={{display:'flex',flexDirection:'row-reverse',gap:p.fontSize*0.24,textShadow:shadow}}>{lines.map((line,i)=><div key={i} style={{writingMode:'vertical-rl',textOrientation:'mixed',fontSize:p.fontSize,lineHeight:1.15,whiteSpace:'pre'}}>{line}</div>)}</div> : <div style={{width:1040,textAlign:'center',whiteSpace:'pre',fontSize:p.fontSize,lineHeight:p.lineHeight,textShadow:shadow}}>{p.text}</div>}
  </div>
 </AbsoluteFill>;
}
