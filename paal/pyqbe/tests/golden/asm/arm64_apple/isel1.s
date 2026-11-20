.text
.balign 4
.globl _f
_f:
	hint	#34
	lsl	x0, x0, #3
	adrp	x2, _a@page
	add	x2, x2, _a@pageoff
	add	x0, x0, x2
	lsl	x1, x1, #2
	add	x0, x0, x1
	ldr	w0, [x0]
	ret
/* end function f */

