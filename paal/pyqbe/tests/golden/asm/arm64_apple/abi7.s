.text
.balign 4
.globl _test
_test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	adrp	x0, _s@page
	add	x0, x0, _s@pageoff
	add	x0, x0, #8
	ldr	x1, [x0]
	adrp	x0, _s@page
	add	x0, x0, _s@pageoff
	add	x0, x0, #0
	ldr	x0, [x0]
	ldp	x29, x30, [sp], 16
	ret
/* end function test */

