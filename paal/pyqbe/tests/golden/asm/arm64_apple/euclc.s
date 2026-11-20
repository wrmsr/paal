.text
.balign 4
.globl _test
_test:
	hint	#34
	movz	w1, #747
	movz	w0, #380
L1:
	cbz	w0, L3
	sdiv	w17, w1, w0
	msub	w1, w17, w0, w1
	mov	w17, w0
	mov	w0, w1
	mov	w1, w17
	b	L1
L3:
	mov	w0, w1
	ret
/* end function test */

