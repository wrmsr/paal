.text
.balign 16
.globl test
test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 747
	li a0, 380
.L1:
	beqz a0, .L3
	remw t0, t0, a0
	mv t6, a0
	mv a0, t0
	mv t0, t6
	j .L1
.L3:
	mv a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
