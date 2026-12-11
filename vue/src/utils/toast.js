/**
 * 轻量消息提示组件，提供与 Element Plus 的 ElMessage / ElMessageBox
 * 相同风格的调用方式，避免额外引入 Element Plus 依赖。
 */

const TYPE_COLOR = {
  success: '#31a272',
  warning: '#e6a23c',
  error: '#d9534f',
  info: '#3da9e5',
}

function showMessage(message, type = 'info', duration = 2000) {
  const el = document.createElement('div')
  el.textContent = message
  Object.assign(el.style, {
    position: 'fixed',
    top: '20px',
    left: '50%',
    transform: 'translateX(-50%)',
    zIndex: '3000',
    padding: '10px 18px',
    borderRadius: '6px',
    background: TYPE_COLOR[type] || TYPE_COLOR.info,
    color: '#fff',
    fontSize: '14px',
    boxShadow: '0 4px 16px rgba(0, 0, 0, 0.15)',
  })
  document.body.appendChild(el)
  setTimeout(() => el.remove(), duration)
}

export const ElMessage = {
  success: (message) => showMessage(message, 'success'),
  warning: (message) => showMessage(message, 'warning'),
  error: (message) => showMessage(message, 'error'),
  info: (message) => showMessage(message, 'info'),
}

/**
 * ElMessageBox.confirm(message, title, options) -> Promise
 * 用户点“确定”时 resolve，点“取消”时 reject。
 */
export const ElMessageBox = {
  confirm(message, title = '提示', options = {}) {
    return new Promise((resolve, reject) => {
      const {
        confirmButtonText = '确定',
        cancelButtonText = '取消',
        type = 'warning',
        showCancel = true,
      } = options

      const mask = document.createElement('div')
      Object.assign(mask.style, {
        position: 'fixed',
        inset: '0',
        background: 'rgba(0, 0, 0, 0.4)',
        zIndex: '2000',
        display: 'grid',
        placeItems: 'center',
      })

      const box = document.createElement('div')
      Object.assign(box.style, {
        width: '420px',
        maxWidth: 'calc(100vw - 32px)',
        padding: '20px',
        borderRadius: '10px',
        background: '#fff',
        boxShadow: '0 8px 30px rgba(0, 0, 0, 0.2)',
      })

      const titleEl = document.createElement('h3')
      titleEl.textContent = title
      titleEl.style.cssText = 'margin:0 0 12px;font-size:17px;color:#32465a;'

      const msgEl = document.createElement('p')
      msgEl.textContent = message
      msgEl.style.cssText = 'margin:0 0 20px;font-size:14px;color:#536474;line-height:1.6;white-space:pre-line;max-height:50vh;overflow-y:auto;'
      if (type === 'warning') {
        titleEl.style.color = '#e6a23c'
      }

      const footer = document.createElement('div')
      footer.style.cssText = 'display:flex;justify-content:flex-end;gap:10px;'

      const makeButton = (text, primary, onClick) => {
        const btn = document.createElement('button')
        btn.textContent = text
        btn.style.cssText = [
          'min-height:36px;padding:0 16px;border-radius:6px;cursor:pointer;font-size:13px;',
          primary
            ? 'border:1px solid #3da9e5;background:#3da9e5;color:#fff;'
            : 'border:1px solid #dfe6ea;background:#fff;color:#536474;',
        ].join('')
        btn.onclick = () => {
          mask.remove()
          onClick()
        }
        return btn
      }

      if (showCancel) {
        footer.appendChild(makeButton(cancelButtonText, false, () => reject(new Error('cancel'))))
      }
      footer.appendChild(makeButton(confirmButtonText, true, resolve))

      box.appendChild(titleEl)
      box.appendChild(msgEl)
      box.appendChild(footer)
      mask.appendChild(box)
      document.body.appendChild(mask)
    })
  },

  alert(message, title = '提示', options = {}) {
    return ElMessageBox.confirm(message, title, { ...options, showCancel: false })
  },
}
