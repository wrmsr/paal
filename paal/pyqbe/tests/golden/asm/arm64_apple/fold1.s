.text
.balign 4
.globl _f1
_f1:
	hint	#34
	mov	w0, #-1
	ret
/* end function f1 */

.text
.balign 4
.globl _f2
_f2:
	hint	#34
	mov	w0, #-32
	ret
/* end function f2 */

.text
.balign 4
.globl _f3
_f3:
	hint	#34
	mov	w0, #-5
	ret
/* end function f3 */

.text
.balign 4
.globl _f4
_f4:
	hint	#34
	movz	w0, #0
	ret
/* end function f4 */

.text
.balign 4
.globl _f5
_f5:
	hint	#34
	mov	w0, #1
	ret
/* end function f5 */

.text
.balign 4
.globl _f6
_f6:
	hint	#34
	movz	w0, #0
	ret
/* end function f6 */

