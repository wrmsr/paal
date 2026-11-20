.text
.balign 4
.globl _tests
_tests:
	hint	#34
	adrp	x1, _a@page
	add	x1, x1, _a@pageoff
	mov	w0, #1
	str	w0, [x1]
	adrp	x1, _a@page
	add	x1, x1, _a@pageoff
	mov	w0, #2
	str	w0, [x1]
	adrp	x1, _a@page
	add	x1, x1, _a@pageoff
	mov	w0, #3
	str	w0, [x1]
	adrp	x0, _a@page
	add	x0, x0, _a@pageoff
	str	wzr, [x0]
	ret
/* end function tests */

