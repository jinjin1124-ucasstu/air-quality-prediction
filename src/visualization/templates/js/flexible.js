(function flexible (window, document) {
    var docEl = document.documentElement
    var dpr = window.devicePixelRatio || 1
  
    // adjust body font size
    function setBodyFontSize () {
      if (document.body) {
        document.body.style.fontSize = (12 * dpr) + 'px'
      }
      else {
        document.addEventListener('DOMContentLoaded', setBodyFontSize)
      }
    }
    setBodyFontSize();
  
    // 设计基准 1920x1080（宽 24rem、高 13.5rem，1rem=80px）。
    // 旧实现只按宽度算 rem，换到不同宽高比的屏幕会内容溢出被裁切或高度留白。
    // 改为同时参考宽高取较小缩放比（类似 object-fit: contain），保证任何屏幕完整显示。
    function setRemUnit () {
      var designW = 1920
      var designH = 1080
      var scale = Math.min(docEl.clientWidth / designW, docEl.clientHeight / designH)
      var rem = (designW / 24) * scale
      docEl.style.fontSize = rem + 'px'
    }
  
    setRemUnit()
  
    // reset rem unit on page resize
    window.addEventListener('resize', setRemUnit)
    window.addEventListener('pageshow', function (e) {
      if (e.persisted) {
        setRemUnit()
      }
    })
  
    // detect 0.5px supports
    if (dpr >= 2) {
      var fakeBody = document.createElement('body')
      var testElement = document.createElement('div')
      testElement.style.border = '.5px solid transparent'
      fakeBody.appendChild(testElement)
      docEl.appendChild(fakeBody)
      if (testElement.offsetHeight === 1) {
        docEl.classList.add('hairlines')
      }
      docEl.removeChild(fakeBody)
    }
  }(window, document))
  